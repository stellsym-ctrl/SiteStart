"""Claude, for labelling the permits the rules can't (ADR-009).

One request per permit. A JSON schema limits the answer to the configured categories plus
"Other", and the answer is checked again here. The leads feature passes in the instruction,
categories and your correction examples; this module never reads the database.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass

import anthropic

from sitestart.core.config import get_config

# The design's "small fast model", chosen 2026-09-30. About $1 a month at ~100 permits a week.
MODEL = "claude-haiku-4-5"
MAX_TOKENS = 512
OTHER = "Other"

DEFAULT_INSTRUCTION = (
    "Each message is the work description from one San Francisco building permit. "
    "Choose the one category that best describes the main work, and write a plain-English "
    "summary of the work in one sentence of at most 20 words. Use Other when no category fits."
)


class ClaudeError(RuntimeError):
    """Claude rejected the request or answered with something unusable."""


class ClaudeUnavailable(ClaudeError):
    """Claude could not be reached or stayed overloaded after retries. Worth trying again later."""


@dataclass(frozen=True)
class LabelExample:
    """One of your label corrections, shown to Claude as an example."""

    description: str
    category: str
    summary: str | None = None


@dataclass(frozen=True)
class Label:
    category: str
    summary: str | None
    refused: bool = False  # Claude declined to answer; the category is Other
    input_tokens: int = 0
    output_tokens: int = 0


def make_client(api_key: str | None = None, **kwargs) -> anthropic.Anthropic:
    """The SDK retries connection errors, throttling and server errors itself, with backoff."""
    return anthropic.Anthropic(
        api_key=api_key or get_config().require("anthropic_api_key"),
        max_retries=4,
        timeout=60.0,
        **kwargs,
    )


def label_permit(
    description: str,
    categories: Sequence[str],
    instruction: str | None = None,
    examples: Sequence[LabelExample] = (),
    client: anthropic.Anthropic | None = None,
) -> Label:
    """A category from `categories` (or Other) and a one-line summary for one permit."""
    if not categories:
        raise ValueError("No categories are configured; add them on the Settings page")
    client = client or make_client()
    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            # Stable text first so it can be cached. Haiku 4.5 caches only from 4,096 tokens, so
            # this starts paying off once the examples grow; below that it is simply ignored.
            system=[
                {
                    "type": "text",
                    "text": system_prompt(categories, instruction, examples),
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": description.strip() or "(no description)"}],
            output_config={"format": {"type": "json_schema", "schema": answer_schema(categories)}},
        )
    except anthropic.APIConnectionError as error:
        raise ClaudeUnavailable(f"Could not reach Claude: {error}") from error
    except anthropic.APIStatusError as error:
        # 429 throttled, 5xx server errors, 529 overloaded: still failing after the SDK's retries.
        if error.status_code == 429 or error.status_code >= 500:
            raise ClaudeUnavailable(f"Claude unavailable ({error.status_code})") from error
        raise ClaudeError(f"Claude rejected the request ({error.status_code}): {error}") from error

    usage = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }
    if response.stop_reason == "refusal":
        return Label(OTHER, None, refused=True, **usage)
    if response.stop_reason != "end_turn":
        raise ClaudeError(f"Claude stopped early ({response.stop_reason}); no usable answer")

    text = next((block.text for block in response.content if block.type == "text"), "")
    try:
        answer = json.loads(text)
        category, summary = answer["category"], answer["summary"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ClaudeError(f"Claude's answer wasn't the expected JSON: {text!r}") from error
    return Label(
        category=category if category in categories else OTHER,  # ADR-009: anything else is Other
        summary=(summary or "").strip() or None,
        **usage,
    )


def system_prompt(
    categories: Sequence[str], instruction: str | None, examples: Sequence[LabelExample]
) -> str:
    """The same inputs always give the same text, so repeated requests share a cacheable prefix."""
    parts = [
        (instruction or DEFAULT_INSTRUCTION).strip(),
        "<categories>\n" + "\n".join(choices(categories)) + "\n</categories>",
    ]
    if examples:
        shown = "\n".join(
            "<example>\n"
            f"<description>{example.description.strip()}</description>\n"
            f"<category>{example.category}</category>\n"
            f"<summary>{(example.summary or '').strip()}</summary>\n"
            "</example>"
            for example in examples
        )
        parts.append(f"Labels you have corrected before:\n<examples>\n{shown}\n</examples>")
    return "\n\n".join(parts)


def answer_schema(categories: Sequence[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": choices(categories)},
            "summary": {"type": "string"},
        },
        "required": ["category", "summary"],
        "additionalProperties": False,
    }


def choices(categories: Sequence[str]) -> list[str]:
    """The categories Claude may answer with: yours, in order, then Other, each once."""
    return list(dict.fromkeys([*categories, OTHER]))
