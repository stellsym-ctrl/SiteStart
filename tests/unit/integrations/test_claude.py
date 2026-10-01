"""The Claude client, run through the real Anthropic SDK against a fake API."""

import json

import anthropic
import httpx2
import pytest

from sitestart.integrations import claude
from sitestart.integrations.claude import OTHER, LabelExample

CATEGORIES = ["Kitchen", "Bathroom", "Roofing", "Tenant improvement"]
DESCRIPTION = "reroofing: tear off old roof. underlayment; installation of roof material."


class FakeClaude:
    """Answers like the Messages API and records each request body."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.bodies: list[dict] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.bodies.append(json.loads(request.content))
        return self.responses.pop(0)


def answer(category="Roofing", summary="Replace the roof.", stop_reason="end_turn", content=None):
    text = json.dumps({"category": category, "summary": summary})
    return httpx2.Response(
        200,
        json={
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": claude.MODEL,
            "content": [{"type": "text", "text": text}] if content is None else content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 420, "output_tokens": 18},
        },
    )


def error(status, kind="api_error"):
    return httpx2.Response(
        status, json={"type": "error", "error": {"type": kind, "message": "something went wrong"}}
    )


def client_for(fake):
    http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(fake))
    return anthropic.Anthropic(api_key="test-key", http_client=http, max_retries=0)


def label(fake, **kwargs):
    return claude.label_permit(DESCRIPTION, CATEGORIES, client=client_for(fake), **kwargs)


# --- the request -----------------------------------------------------------------------------


def test_request_uses_haiku_and_limits_the_answer_to_the_categories():
    fake = FakeClaude(answer())
    label(fake)
    body = fake.bodies[0]
    assert body["model"] == "claude-haiku-4-5"
    schema = body["output_config"]["format"]["schema"]
    assert schema["properties"]["category"]["enum"] == [*CATEGORIES, OTHER]
    assert schema["required"] == ["category", "summary"]
    assert body["messages"] == [{"role": "user", "content": DESCRIPTION}]


def test_stable_instructions_go_in_the_cached_system_prompt():
    fake = FakeClaude(answer())
    examples = [LabelExample("new kitchen cabinets and counters", "Kitchen", "Kitchen remodel.")]
    label(fake, instruction="Label permits.", examples=examples)
    (system,) = fake.bodies[0]["system"]
    assert system["cache_control"] == {"type": "ephemeral"}
    assert system["text"].startswith("Label permits.")
    assert "Tenant improvement\nOther" in system["text"]
    assert "<description>new kitchen cabinets and counters</description>" in system["text"]


def test_the_system_prompt_is_identical_for_identical_inputs():
    examples = [LabelExample("a", "Kitchen", "b")]
    first = claude.system_prompt(CATEGORIES, None, examples)
    assert first == claude.system_prompt(list(CATEGORIES), None, list(examples))
    assert first.startswith(claude.DEFAULT_INSTRUCTION)


def test_other_is_listed_once_even_if_configured():
    assert claude.choices(["Kitchen", "Other"]) == ["Kitchen", "Other"]


def test_no_categories_is_an_error_before_any_request():
    fake = FakeClaude()
    with pytest.raises(ValueError, match="Settings"):
        claude.label_permit(DESCRIPTION, [], client=client_for(fake))
    assert fake.bodies == []


# --- the answer ------------------------------------------------------------------------------


def test_a_normal_answer_becomes_a_label():
    result = label(FakeClaude(answer("Roofing", "  Tear off and replace the roof.  ")))
    assert result == claude.Label("Roofing", "Tear off and replace the roof.", False, 420, 18)


def test_a_category_not_on_the_list_becomes_other():
    assert label(FakeClaude(answer("Solar"))).category == OTHER


def test_an_empty_summary_becomes_none():
    assert label(FakeClaude(answer(summary="   "))).summary is None


def test_a_refusal_is_labelled_other_and_flagged():
    result = label(FakeClaude(answer(stop_reason="refusal", content=[])))
    assert (result.category, result.summary, result.refused) == (OTHER, None, True)


def test_a_cut_off_answer_is_an_error():
    with pytest.raises(claude.ClaudeError, match="max_tokens"):
        label(FakeClaude(answer(stop_reason="max_tokens")))


def test_an_answer_that_is_not_json_is_an_error():
    content = [{"type": "text", "text": "Roofing"}]
    with pytest.raises(claude.ClaudeError, match="expected JSON"):
        label(FakeClaude(answer(content=content)))


# --- failures --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "kind"), [(429, "rate_limit_error"), (500, "api_error"), (529, "overloaded_error")]
)
def test_throttling_and_outages_are_worth_retrying_later(status, kind):
    with pytest.raises(claude.ClaudeUnavailable):
        label(FakeClaude(error(status, kind)))


def test_a_connection_failure_is_worth_retrying_later():
    def refuse(request):
        raise httpx2.ConnectError("network down")

    with pytest.raises(claude.ClaudeUnavailable):
        claude.label_permit(DESCRIPTION, CATEGORIES, client=client_for(refuse))


def test_a_bad_api_key_is_not_retried_later():
    with pytest.raises(claude.ClaudeError) as raised:
        label(FakeClaude(error(401, "authentication_error")))
    assert not isinstance(raised.value, claude.ClaudeUnavailable)
