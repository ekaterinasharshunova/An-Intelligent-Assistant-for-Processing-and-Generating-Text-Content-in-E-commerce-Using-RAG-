"""Облегченные проверки сгенерированных выходных данных модели"""

from __future__ import annotations

import re


def description_output_needs_fallback(
    text: str,
    characteristics: str = "",
) -> bool:
    normalized = " ".join((text or "").split())
    if len(normalized.replace(" ", "")) < 120:
        return True

    block_line_count = sum(
        1
        for line in (text or "").splitlines()
        if re.match(r"^\s*-\s+\S+", line)
    )
    if normalized.count(" - ") < 2 and block_line_count < 3:
        return True

    try:
        from app.validation.validator import DescriptionValidator

        validation = DescriptionValidator().validate(normalized, characteristics)
    except Exception:
        return False

    return any(
        issue.level == "error" and issue.category == "format"
        for issue in validation.issues
    )
