"""Структуры результата валидации описания."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ValidationIssue:
    level: str
    category: str
    message: str
    found_text: str = ""


@dataclass
class ValidationResult:
    is_valid: bool
    score: float
    issues: list[ValidationIssue]

    @classmethod
    def from_issues(cls, issues: list[ValidationIssue]) -> "ValidationResult":
        errors_count = sum(1 for issue in issues if issue.level == "error")
        warnings_count = sum(1 for issue in issues if issue.level == "warning")
        score = max(0.0, 1.0 - 0.15 * errors_count - 0.05 * warnings_count)
        return cls(
            is_valid=errors_count == 0,
            score=round(score, 4),
            issues=issues,
        )

    @property
    def errors(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == "warning"]

    def to_excel_string(self) -> str:
        if not self.issues:
            return "OK"

        lines = []
        for issue in self.issues:
            prefix = "ERROR" if issue.level == "error" else "WARNING"
            found = f" | найдено: {issue.found_text}" if issue.found_text else ""
            lines.append(f"{prefix} [{issue.category}] {issue.message}{found}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "score": self.score,
            "issues": [asdict(issue) for issue in self.issues],
        }
