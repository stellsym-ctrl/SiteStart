"""What a program reports when it finishes. The scheduler records it in the runs table."""

from dataclasses import dataclass, field


@dataclass
class Outcome:
    counts: dict[str, int] = field(default_factory=dict)
    # Problems that didn't stop the program but need a look; they turn the run amber.
    flags: list[str] = field(default_factory=list)
    # Information for whoever runs the program, such as permits on Hold. Shown, not stored.
    notes: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "Flagged" if self.flags else "OK"
