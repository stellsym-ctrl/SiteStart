"""Program: label (step 6). Runs after enrich (ADR-027).

Gives each of the week's Leads a category from the list in Settings and a one-line summary.
Keyword rules decide the category where one matches; Claude writes every summary and decides
the category for the rest (ADR-009, ADR-028). If Claude can't be reached, leads keep any rule
category, wait for a summary, and the run is flagged; the next run finishes them.
"""

import logging

import anthropic
from sqlalchemy.engine import Engine

from sitestart.core import settings_store
from sitestart.core.clock import Week
from sitestart.core.config import MissingSetting
from sitestart.core.database import transaction
from sitestart.core.outcome import Outcome
from sitestart.ingestion import repository as ingestion
from sitestart.integrations import claude
from sitestart.leads import repository as leads
from sitestart.leads.label_rules import rule_category
from sitestart.leads.repository import Labelling

log = logging.getLogger(__name__)


class LabelError(RuntimeError):
    """label can't run, for example because no categories are set."""


def run(
    week: Week, *, engine: Engine | None = None, client: anthropic.Anthropic | None = None
) -> Outcome:
    with transaction(engine) as conn:
        categories = settings_store.get(conn, settings_store.CATEGORIES)
        if not categories:
            raise LabelError("No categories are set; add them on the Settings page")
        instruction = settings_store.get(conn, settings_store.AI_INSTRUCTION)
        examples = [
            claude.LabelExample(row.description, row.category, row.summary)
            for row in leads.label_examples(conn)
        ]
        todo = leads.leads_to_label(conn, week.start)
        permits = ingestion.current_permits(conn, [lead.permit_number for lead in todo])

    labellings: list[Labelling] = []
    unavailable: str | None = None
    failed: list[str] = []
    refused: list[str] = []
    tokens = {"input_tokens": 0, "output_tokens": 0}
    for lead in todo:
        permit = permits.get(lead.permit_number)
        description = (permit.description if permit else None) or ""
        by_rule = rule_category(description, bool(permit and permit.reroof), categories)

        answer = None
        if unavailable is None:
            try:
                client = client or claude.make_client()
                answer = claude.label_permit(description, categories, instruction, examples, client)
            except (claude.ClaudeUnavailable, MissingSetting) as error:
                unavailable = str(error)
            except claude.ClaudeError as error:
                log.warning("Claude couldn't label %s: %s", lead.permit_number, error)
                failed.append(lead.permit_number)
        if answer is not None:
            tokens["input_tokens"] += answer.input_tokens
            tokens["output_tokens"] += answer.output_tokens
            if answer.refused:
                refused.append(lead.permit_number)

        if by_rule:
            category, source = by_rule, "rules"
        elif answer is not None:
            category, source = answer.category, "claude"
        else:
            category, source = None, None
        if answer is None:
            summary = None  # retried on the next run
        elif answer.refused:
            summary = ""  # empty rather than none, so a refusal isn't retried every week
        else:
            summary = answer.summary
        labellings.append(Labelling(lead.permit_number, category, summary, source))

    with transaction(engine) as conn:
        leads.save_labels(conn, labellings)

    waiting = [lab for lab in labellings if lab.summary is None]
    outcome = Outcome(
        counts={
            "to_label": len(todo),
            "by_rules": sum(1 for lab in labellings if lab.label_source == "rules"),
            "by_claude": sum(1 for lab in labellings if lab.label_source == "claude"),
            "summaries": sum(1 for lab in labellings if lab.summary),
            "waiting_for_claude": len(waiting),
            **tokens,
        }
    )
    if unavailable:
        outcome.flags.append(
            f"Claude unavailable ({unavailable}); {len(waiting)} leads have no summary yet "
            "and will be finished on the next run"
        )
    if failed:
        outcome.flags.append(f"Claude couldn't label {len(failed)} leads: {', '.join(failed)}")
    if refused:
        outcome.flags.append(
            f"Claude declined {len(refused)} leads, labelled without a summary: "
            + ", ".join(refused)
        )
    return outcome
