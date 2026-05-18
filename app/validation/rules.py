"""Формальные правила проверки описаний Befree."""

from __future__ import annotations

import re

from app.validation.result import ValidationIssue


FORBIDDEN_WORDS = [
    "премиальный",
    "премиальная",
    "премиальное",
    "премиум",
    "элитный",
    "элитная",
    "элитное",
    "эксклюзивный",
    "эксклюзивная",
    "эксклюзивное",
    "люксовый",
    "люксовая",
    "люксовое",
    "безупречный",
    "безупречная",
    "безупречное",
    "идеальный выбор",
    "идеальный образ",
    "идеально подойдёт",
    "идеально подойдет",
    "не упустите",
    "не упусти",
    "закажите прямо сейчас",
    "закажи прямо сейчас",
    "обновите свой гардероб",
    "обновите гардероб",
    "представляем вам",
    "представляем вашему вниманию",
    "вас ждёт",
    "вас ждет",
    "откройте для себя",
    "замечательная",
    "замечательный",
    "замечательное",
    "восхитительная",
    "восхитительный",
    "ozon",
    "озон",
    "wildberries",
    "вайлдберриз",
    "вб",
    "маркетплейс",
]

GREETINGS_PATTERNS = [
    r"\bЗдравствуйте\b",
    r"\bДобрый\s+(день|вечер|утро)\b",
    r"^Привет[!,. ]",
]

VY_PATTERNS = [
    r"\bВашему?\b",
    r"\bваш(а|у|ему|им|ей)?\b",
    r"\bвас\b",
    r"\bвам\b",
    r"\bВы\b",
]

ARTICLE_PATTERN = re.compile(r"\bBF\d{6,}\w*\b", re.IGNORECASE)
EMOJI_PATTERN = re.compile(r"[\U0001F300-\U0001F9FF\U00002600-\U000027BF]")


def _context(text: str, start: int, end: int, size: int = 24) -> str:
    left = max(0, start - size)
    right = min(len(text), end + size)
    return text[left:right].strip()


def _issue(level: str, category: str, message: str, found_text: str = "") -> ValidationIssue:
    return ValidationIssue(
        level=level,
        category=category,
        message=message,
        found_text=found_text,
    )


def _dash_block_lines(text: str) -> list[str]:
    return [
        line.strip()
        for line in text.splitlines()
        if re.match(r"^\s*-\s+\S+", line)
    ]


def _looks_like_etalon_blocks(text: str) -> bool:
    dash_lines = _dash_block_lines(text)
    if len(dash_lines) < 3 or len(dash_lines) > 5:
        return False
    long_lines = [line for line in dash_lines[:3] if len(line) >= 45]
    markdownish = [
        line
        for line in dash_lines
        if re.search(r"\*\*|^\s*-\s+\*\*|:\s*$|^[^-]*:\s", line[:60])
    ]
    return len(long_lines) == 3 and not markdownish


def check_markdown_and_lists(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    for match in re.finditer(r"\*\*[^*]+\*\*", text):
        issues.append(_issue("error", "format", "Markdown-жирный запрещён", match.group(0)))

    for match in re.finditer(r"(?<!\*)\*[^*\n]+\*(?!\*)", text):
        issues.append(_issue("error", "format", "Markdown-курсив запрещён", match.group(0)))

    for match in re.finditer(r"^#{1,6}\s.+", text, flags=re.MULTILINE):
        issues.append(_issue("error", "format", "Markdown-заголовки запрещены", match.group(0)))

    bullet_pattern = re.compile(r"^\s*[•·*]\s+.+", flags=re.MULTILINE)
    for match in bullet_pattern.finditer(text):
        issues.append(_issue("error", "format", "Маркированные списки запрещены", match.group(0)))

    dash_bullets = list(re.finditer(r"^\s*-\s+.+", text, flags=re.MULTILINE))
    if dash_bullets and not _looks_like_etalon_blocks(text):
        for match in dash_bullets:
            issues.append(_issue("error", "format", "Маркированные списки запрещены", match.group(0)))

    for match in re.finditer(r"^\s*\d+\.\s+.+", text, flags=re.MULTILINE):
        issues.append(_issue("error", "format", "Нумерованные списки запрещены", match.group(0)))

    return issues


def check_structure(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    separator_count = text.count(" - ")
    block_line_count = len(_dash_block_lines(text))

    if separator_count < 2 and block_line_count < 3:
        issues.append(
            _issue(
                "error",
                "format",
                "Нарушена трёхблочная структура: нужно минимум 2 разделителя \" - \"",
                text[:120],
            )
        )
    elif separator_count > 6 or block_line_count > 5:
        issues.append(
            _issue(
                "warning",
                "format",
                "Слишком много разделителей или блоков, похоже на список",
                text[:120],
            )
        )

    return issues


def check_forbidden_words(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    lowered = text.lower()
    for word in FORBIDDEN_WORDS:
        start = lowered.find(word.lower())
        if start != -1:
            issues.append(
                _issue(
                    "error",
                    "forbidden_word",
                    f"Запрещённое слово или фраза: {word}",
                    _context(text, start, start + len(word)),
                )
            )
    return issues


def check_greetings(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for pattern in GREETINGS_PATTERNS:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.MULTILINE):
            issues.append(
                _issue(
                    "error",
                    "greeting",
                    "В описании товара не должно быть приветствий",
                    match.group(0),
                )
            )
    return issues


def check_articles(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for match in ARTICLE_PATTERN.finditer(text):
        issues.append(
            _issue(
                "error",
                "article",
                "Артикул не нужен в готовом описании товара",
                match.group(0),
            )
        )
    return issues


def check_exclamation_marks(text: str) -> list[ValidationIssue]:
    matches = list(re.finditer("!", text))
    count = len(matches)
    if count == 0:
        return []

    if count > 2:
        return [
            _issue(
                "error",
                "punctuation",
                "В описании больше двух восклицательных знаков",
                f"! x {count}",
            )
        ]

    return [
        _issue(
            "warning",
            "punctuation",
            "В описаниях Befree лучше не использовать восклицательные знаки",
            match.group(0),
        )
        for match in matches
    ]


def check_vy_forms(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for pattern in VY_PATTERNS:
        for match in re.finditer(pattern, text):
            issues.append(
                _issue(
                    "warning",
                    "tone",
                    "В описании товара обращение должно быть на «ты», не на «вы»",
                    match.group(0),
                )
            )
    return issues


def check_emoji(text: str) -> list[ValidationIssue]:
    return [
        _issue("error", "emoji", "Эмодзи запрещены в описании товара", match.group(0))
        for match in EMOJI_PATTERN.finditer(text)
    ]


def check_formal_rules(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    issues.extend(check_markdown_and_lists(text))
    issues.extend(check_structure(text))
    issues.extend(check_forbidden_words(text))
    issues.extend(check_greetings(text))
    issues.extend(check_articles(text))
    issues.extend(check_exclamation_marks(text))
    issues.extend(check_vy_forms(text))
    issues.extend(check_emoji(text))
    return issues
