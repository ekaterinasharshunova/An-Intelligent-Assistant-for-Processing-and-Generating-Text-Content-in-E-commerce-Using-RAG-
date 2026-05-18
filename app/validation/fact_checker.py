"""Проверка фактов описания по исходным характеристикам товара."""

from __future__ import annotations

import re

from app.validation.result import ValidationIssue


KNOWN_KEYS = [
    "продуктовая группа (атрибут befree)",
    "ассортимент (атрибут befree)",
    "подкатегория ecom",
    "категория ecom",
    "длина брюк/джинсов",
    "тип посадки",
    "фактура материала",
    "вид застежки",
    "вид застёжки",
    "вырез горловины",
    "декоративные элементы",
    "конструктивные элементы",
    "особенности модели",
    "тип рукава",
    "тип изделия",
    "тип карманов",
    "модель джинс",
    "плотность ткани",
    "уникальное товарное преимущество",
    "номенклатура",
    "материал",
    "посадка",
    "сезонность",
    "назначение",
    "состав",
    "покрой",
    "рисунок",
    "принт",
    "размер",
    "длина",
    "пол",
    "plus size",
]

MATERIAL_KEYWORDS = {
    "denim cloth": ["деним", "джинс", "джинсов"],
    "jersey cloth": ["трикотаж", "джерси", "футер", "рибана"],
    "knit": ["трикотаж", "вязан", "knit"],
    "woven": ["плетен"],
    "lace": ["кружев", "lace", "ажур"],
    "fur": ["мех", "меховой", "шерпа"],
    "leather": ["кожа", "кожан", "экокож"],
    "wool": ["шерсть", "шерстян"],
    "cotton": ["хлопок", "хлопков"],
    "linen": ["лён", "лен", "льнян"],
    "viscose": ["вискоз"],
    "polyester": ["полиэст", "polyester"],
    "silk": ["шёлк", "шелк"],
}

INCOMPATIBLE_MATERIAL_TEXTURE = [
    ("denim cloth", ["в рубчик", "трикотажный", "трикотажная", "вязан"]),
    ("knit", ["джинсов", "деним"]),
    ("jersey cloth", ["джинсов", "деним"]),
    ("lace", ["джинсов", "деним", "вязан"]),
]

NO_FASTENER_VALUES = ["отсутствует", "отсутствуют", "без застежки", "без застёжки", "нет"]
FASTENER_KEYWORDS = {
    "молния": ["молни", "zip"],
    "пуговицы": ["пуговиц", "пуговиц"],
    "кнопки": ["кнопк"],
    "шнуровка": ["шнуровк", "шнур"],
    "крючки": ["крючк"],
    "завязки": ["завязк", "завяз"],
    "резинка": ["резинк"],
}

NO_DECOR_VALUES = ["отсутствуют", "отсутствует", "нет", "без элементов", "без декоративных элементов"]
DECOR_ERROR_KEYWORDS = ["вышивк", "кружев", "бусин", "стразы", "пайетк", "аппликац", "бахром", "рюш", "оборк"]
DECOR_WARNING_KEYWORDS = ["принт", "узор"]

NO_SLEEVES_TYPES = ["на бретельках", "на бретелях", "майка", "топ", "корсет", "без рукавов"]
SLEEVE_KEYWORDS = [
    "длинные рукава",
    "короткие рукава",
    "рукава 3/4",
    "рукав-фонарик",
    "объёмные рукава",
    "объемные рукава",
    "пышные рукава",
]

EXCLUSIVE_TYPES = {
    "рубашка": ["платье", "брюки", "юбка", "куртка", "топ"],
    "блузка": ["платье", "брюки", "юбка", "куртка"],
    "топ": ["платье", "рубашка", "куртка", "блузка"],
    "платье": ["рубашка", "блузка", "топ", "брюки", "юбка"],
    "брюки": ["платье", "юбка", "шорты", "рубашка"],
    "джинсы": ["платье", "юбка", "шорты", "рубашка", "блузка"],
    "юбка": ["брюки", "джинсы", "рубашка", "платье"],
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


def _issue(level: str, category: str, message: str, found_text: str = "") -> ValidationIssue:
    return ValidationIssue(level=level, category=category, message=message, found_text=found_text)


def parse_characteristics(text: str) -> dict[str, str]:
    """
    Парсит характеристики формата "Ключ: значение, Ключ: значение".

    В реальном Excel часть строк приходит без запятых между полями, поэтому
    парсер ищет известные ключи и забирает текст до следующего ключа.
    """
    normalized_text = text.replace("\n", " ")
    key_pattern = "|".join(re.escape(key) for key in sorted(KNOWN_KEYS, key=len, reverse=True))
    pattern = re.compile(rf"(?P<key>{key_pattern})\s*:", flags=re.IGNORECASE)
    matches = list(pattern.finditer(normalized_text))

    result: dict[str, str] = {}
    if matches:
        for index, match in enumerate(matches):
            key = _normalize(match.group("key"))
            start = match.end()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized_text)
            value = normalized_text[start:end].strip(" ,;")
            if value:
                result[key] = value
        return result

    for part in normalized_text.split(","):
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        result[_normalize(key)] = value.strip()

    return result


def _contains_any(text: str, values: list[str]) -> bool:
    return any(value in text for value in values)


def _find_material_key(material_value: str) -> str | None:
    normalized = _normalize(material_value)
    for material in MATERIAL_KEYWORDS:
        if material in normalized:
            return material
    return None


def check_material(description: str, chars: dict[str, str]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    material_value = chars.get("материал", "")
    material_key = _find_material_key(material_value)
    if not material_key:
        return issues

    description_norm = _normalize(description)
    allowed_roots = set(MATERIAL_KEYWORDS[material_key])
    forbidden_roots = {
        root
        for material, roots in MATERIAL_KEYWORDS.items()
        if material != material_key
        for root in roots
        if root not in allowed_roots
    }

    for root in forbidden_roots:
        escaped = re.escape(root)
        patterns = [
            rf"из\s+\w*{escaped}\w*\s+ткан",
            rf"из\s+(плотн\w+\s+|тонк\w+\s+|мягк\w+\s+|легк\w+\s+)?\w*{escaped}\w*",
            rf"\w*{escaped}\w*\s+ткан",
            rf"\w*{escaped}\w*\s+материал",
        ]
        for pattern in patterns:
            match = re.search(pattern, description_norm)
            if match:
                context = description_norm[match.start(): match.end() + 24]
                if root.startswith("хлоп") and material_key == "denim cloth" and re.search(r"деним|джинс", context):
                    continue
                if root.startswith("хлоп") and material_key in {"jersey cloth", "knit"}:
                    continue
                issues.append(
                    _issue(
                        "warning",
                        "material_mismatch",
                        f"Материал в описании может противоречить характеристике: {material_value}",
                        match.group(0),
                    )
                )
                return issues

    return issues


def check_incompatible_texture(description: str, chars: dict[str, str]) -> list[ValidationIssue]:
    material_key = _find_material_key(chars.get("материал", ""))
    if not material_key:
        return []

    description_norm = _normalize(description)
    issues: list[ValidationIssue] = []
    for material, forbidden_phrases in INCOMPATIBLE_MATERIAL_TEXTURE:
        if material != material_key:
            continue
        for phrase in forbidden_phrases:
            if phrase in description_norm:
                issues.append(
                    _issue(
                        "error",
                        "material_texture_mismatch",
                        f"Фактура «{phrase}» несовместима с материалом {material}",
                        phrase,
                    )
                )
    return issues


def check_fastener(description: str, chars: dict[str, str]) -> list[ValidationIssue]:
    fastener_value = _normalize(chars.get("вид застежки", "") or chars.get("вид застёжки", ""))
    if not fastener_value:
        return []

    description_norm = _normalize(description)
    if "без застежк" in description_norm and _contains_any(fastener_value, NO_FASTENER_VALUES):
        description_without_negative = description_norm.replace("без застежки", "").replace("без застежек", "")
    else:
        description_without_negative = description_norm

    all_roots = [root for roots in FASTENER_KEYWORDS.values() for root in roots]

    if _contains_any(fastener_value, NO_FASTENER_VALUES):
        for root in all_roots:
            if root in description_without_negative:
                return [
                    _issue(
                        "error",
                        "fastener_mismatch",
                        "В характеристиках застёжка отсутствует, но в описании она упомянута",
                        root,
                    )
                ]
        return []

    expected_roots = [
        root
        for fastener, roots in FASTENER_KEYWORDS.items()
        if fastener in fastener_value
        for root in roots
    ]
    forbidden_roots = [root for root in all_roots if root not in expected_roots]
    for root in forbidden_roots:
        if root in description_without_negative:
            return [
                _issue(
                    "warning",
                    "fastener_mismatch",
                    f"Застёжка в описании может противоречить характеристике: {fastener_value}",
                    root,
                )
            ]

    return []


def check_decor(description: str, chars: dict[str, str]) -> list[ValidationIssue]:
    decor_value = _normalize(chars.get("декоративные элементы", ""))
    if not decor_value or not _contains_any(decor_value, NO_DECOR_VALUES):
        return []

    description_norm = _normalize(description)
    description_without_negative = (
        description_norm
        .replace("без декоративных элементов", "")
        .replace("без декора", "")
        .replace("без элементов", "")
    )
    issues: list[ValidationIssue] = []

    for root in DECOR_ERROR_KEYWORDS:
        if root in description_without_negative:
            issues.append(
                _issue(
                    "error",
                    "decor_mismatch",
                    "В характеристиках декор отсутствует, но в описании он упомянут",
                    root,
                )
            )

    drawing_value = _normalize(chars.get("рисунок", "") or chars.get("принт", ""))
    has_declared_print = drawing_value and drawing_value not in {"нет", "без рисунка", "без принта"}
    for root in DECOR_WARNING_KEYWORDS:
        if root in description_without_negative and not has_declared_print:
            issues.append(
                _issue(
                    "warning",
                    "decor_mismatch",
                    "Упоминание принта/узора не подтверждено характеристиками",
                    root,
                )
            )

    return issues


def check_sleeves(description: str, chars: dict[str, str]) -> list[ValidationIssue]:
    values = " ".join(
        _normalize(chars.get(key, ""))
        for key in ["тип изделия", "вырез горловины", "тип рукава"]
    )
    if not _contains_any(values, NO_SLEEVES_TYPES):
        return []

    description_norm = _normalize(description)
    issues: list[ValidationIssue] = []
    for phrase in SLEEVE_KEYWORDS:
        if phrase in description_norm:
            issues.append(
                _issue(
                    "error",
                    "sleeve_mismatch",
                    "В описании упомянуты рукава у изделия без рукавов",
                    phrase,
                )
            )
    return issues


def check_product_type(description: str, chars: dict[str, str]) -> list[ValidationIssue]:
    product_type = _normalize(chars.get("тип изделия", ""))
    if not product_type:
        return []

    first_block = description.split(" - ", 1)[0]
    first_block = first_block.split("\n", 1)[0]
    first_block_norm = _normalize(first_block)

    for expected_type, forbidden_types in EXCLUSIVE_TYPES.items():
        if expected_type not in product_type:
            continue
        for forbidden_type in forbidden_types:
            if re.search(rf"\b{re.escape(forbidden_type)}\b", first_block_norm):
                return [
                    _issue(
                        "warning",
                        "product_type_mismatch",
                        f"Тип изделия в описании может противоречить характеристике: {product_type}",
                        forbidden_type,
                    )
                ]

    return []


def check_facts(description: str, chars: dict[str, str]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    issues.extend(check_material(description, chars))
    issues.extend(check_incompatible_texture(description, chars))
    issues.extend(check_fastener(description, chars))
    issues.extend(check_decor(description, chars))
    issues.extend(check_sleeves(description, chars))
    issues.extend(check_product_type(description, chars))
    return issues
