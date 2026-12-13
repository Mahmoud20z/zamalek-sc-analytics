"""Validation plumbing shared by the cleaning and model stages.

Two severities:

* ``error``  - the row cannot be trusted, so the pipeline stops. Every error is
  collected first, then raised together, so one run shows every problem instead
  of only the first one.
* ``warning`` - the row is usable but something is worth knowing (a delayed
  fixture, a whitespace fix, a partial column). Warnings are counted per check
  and printed in the run report.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


class DataValidationError(RuntimeError):
    """Raised when the raw data cannot be trusted."""

    def __init__(self, report: "ValidationReport") -> None:
        self.report = report
        super().__init__(report.error_summary())


@dataclass(frozen=True)
class Issue:
    check: str
    location: str
    message: str

    def __str__(self) -> str:
        where = f" [{self.location}]" if self.location else ""
        return f"{self.check}{where}: {self.message}"


@dataclass
class ValidationReport:
    """Collects issues and pass counts for one pipeline run."""

    errors: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    checked: Counter = field(default_factory=Counter)
    notes: dict[str, str] = field(default_factory=dict)

    # -- recording ---------------------------------------------------------- #

    def error(self, check: str, message: str, location: str = "") -> None:
        self.errors.append(Issue(check, location, message))

    def warn(self, check: str, message: str, location: str = "") -> None:
        self.warnings.append(Issue(check, location, message))

    def count(self, check: str, rows: int = 1) -> None:
        """Record that `rows` rows passed `check`."""
        self.checked[check] += rows

    def note(self, key: str, message: str) -> None:
        self.notes[key] = message

    # -- querying ----------------------------------------------------------- #

    @property
    def ok(self) -> bool:
        return not self.errors

    def warnings_by_check(self) -> dict[str, list[Issue]]:
        grouped: dict[str, list[Issue]] = {}
        for issue in self.warnings:
            grouped.setdefault(issue.check, []).append(issue)
        return grouped

    def error_summary(self, limit: int = 12) -> str:
        lines = [f"{len(self.errors)} validation error(s):"]
        for issue in self.errors[:limit]:
            lines.append(f"  - {issue}")
        if len(self.errors) > limit:
            lines.append(f"  ... and {len(self.errors) - limit} more")
        return "\n".join(lines)

    # -- output ------------------------------------------------------------- #

    def summary(self) -> str:
        lines = [f"errors: {len(self.errors)}   warnings: {len(self.warnings)}"]
        if self.checked:
            lines.append("checks passed:")
            for check, rows in sorted(self.checked.items()):
                lines.append(f"  - {check}: {rows} row(s)")
        grouped = self.warnings_by_check()
        if grouped:
            lines.append("warnings:")
            for check in sorted(grouped):
                issues = grouped[check]
                lines.append(f"  - {check}: {len(issues)}")
                for issue in issues[:3]:
                    lines.append(f"      {issue.message}")
                if len(issues) > 3:
                    lines.append(f"      ... and {len(issues) - 3} more")
        if self.notes:
            lines.append("notes:")
            for key in sorted(self.notes):
                lines.append(f"  - {key}: {self.notes[key]}")
        return "\n".join(lines)

    def raise_if_errors(self) -> None:
        if self.errors:
            raise DataValidationError(self)
