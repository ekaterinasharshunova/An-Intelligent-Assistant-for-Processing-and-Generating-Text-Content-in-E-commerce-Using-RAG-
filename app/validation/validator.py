"""Главный класс валидатора описаний."""

from __future__ import annotations

from app.validation.fact_checker import check_facts, parse_characteristics
from app.validation.result import ValidationResult
from app.validation.rules import check_formal_rules


class DescriptionValidator:
    """Проверяет описание без вызовов LLM и сетевых запросов."""

    def validate(self, description: str, characteristics: str = "") -> ValidationResult:
        issues = []
        issues.extend(check_formal_rules(description or ""))

        if characteristics:
            chars_dict = parse_characteristics(characteristics)
            issues.extend(check_facts(description or "", chars_dict))

        return ValidationResult.from_issues(issues)
