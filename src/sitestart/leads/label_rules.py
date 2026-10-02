"""Keyword rules that label a permit without Claude (ADR-009, ADR-028).

Rules are tried in order and the first match decides. Each rule only fires when it is confident:
`unless` patterns hold back mixed jobs (a kitchen remodel that also adds a bedroom) for Claude.
A rule whose category is not in the current category list is skipped.

The rules are measured against tests/fixtures/labels/reference_set.csv, 150 permits labelled by
hand, and must stay at least 95% right on the permits they label. Change them with that test.
"""

import re
from dataclasses import dataclass

OTHER = "Other"


@dataclass(frozen=True)
class Rule:
    category: str
    pattern: re.Pattern[str]
    unless: re.Pattern[str] | None = None
    within: int | None = None  # the pattern must start in the first `within` characters

    def matches(self, text: str) -> bool:
        found = self.pattern.search(text)
        if found is None or (self.within is not None and found.start() >= self.within):
            return False
        return not (self.unless and self.unless.search(text))


def _rule(
    category: str, pattern: str, unless: str | None = None, within: int | None = None
) -> Rule:
    return Rule(category, re.compile(pattern), re.compile(unless) if unless else None, within)


# Words that show a job goes beyond the rule's own category.
_ROOMS_AND_STRUCTURE = (
    r"bedroom|family r|media r|living|dining|wet ?bar|kitchenette|stair|addition|\badu\b|deck|"
    r"office|throughout|switch|convert|construct|suite"
)

RULES: tuple[Rule, ...] = (
    _rule("Other", r"\brecommencement\b"),
    _rule("Other", r"\bantennas?\b|\bantenas\b|wireless facility"),
    _rule("ADU or unit legalization", r"\badu\b|accessory dwelling|\blegaliz"),
    # Solar and roofing permits name their subject first ("solar permit:", "re-roofing:"); a
    # late mention ("... add ev charger") is part of a bigger job.
    _rule(
        "Solar or EV charging",
        r"\bsolar\b|photovoltaic|\bpv modules?\b|\bev charg|\bbess\b",
        within=60,
    ),
    _rule("Roofing", r"\bre-?roof|\broofing\b", within=40),
    _rule(
        "Fire protection",
        r"fire alarm|sprinkler|1103\.7\.6|horn strobe|speaker strobe|smoke detect|emergency voice",
        within=80,  # fire work mentioned late is usually part of a bigger build-out
    ),
    _rule(
        "Seismic or foundation",
        r"seismic|soft[- ]story|underpin|foundation|hold ?downs?|shear walls?|strong ?walls?",
    ),
    _rule("Addition", r"\b(horizontal|vertical|rear|side|front) addition\b"),
    _rule("New construction", r"\bnew construction\b|\berect (a|an) "),
    _rule(
        "Mechanical, electrical or plumbing",
        r"deferred (mep|electrical|plumbing|mechanical)|\bhvac\b|\bvav\b|ductwork|"
        r"^(mechanical|electrical|plumbing)( and (mechanical|electrical|plumbing))? work",
    ),
    _rule(
        "Tenant improvement",
        r"\bten[a-z]* improvement|\bt\.?i\b|build-?out|\b(suite|ste)\.? ?#?\d|booths?\b",
    ),
    _rule(
        "Windows, doors or siding",
        r"siding replacement|^(remove and replace|replace) [\w\s]*siding|^(replace|replacement of) "
        r"(\(e\) )?(\d+ )?windows?\b",
    ),
    _rule(
        "Facade, decks and repairs",
        r"dry ?rot|stucco|facade (maintenance|repair)|balcon|\bdecks?\b|stair tread|waterproof|"
        r"exterior (building )?repair",
        unless=r"bedroom|bath|kitchen|addition|\badu\b|remodel|family r",
    ),
    _rule("Kitchen or bath remodel", r"kitchen|\bbath|powder", unless=_ROOMS_AND_STRUCTURE),
    _rule("Other", r"\bdemolition of (a|an|the) |swimming pool"),
)


def rule_category(description: str | None, reroof: bool, categories: list[str]) -> str | None:
    """The category the rules give a permit, or None when Claude should decide.

    Other is always allowed, as it is for Claude, whether or not the list includes it.
    """
    allowed = {*categories, OTHER}
    if reroof and "Roofing" in allowed:
        return "Roofing"
    text = " ".join((description or "").lower().split())
    for rule in RULES:
        if rule.category not in allowed:
            continue
        if rule.matches(text):
            return rule.category
    return None
