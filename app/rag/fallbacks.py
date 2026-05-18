"""Локальные fallback-ответы, если LLM недоступна или слишком медленная."""

from __future__ import annotations

from app.validation.fact_checker import parse_characteristics


MATERIAL_LABELS = {
    "denim cloth": "плотного хлопкового денима",
    "jersey cloth": "мягкого трикотажа",
    "woven": "гладкой ткани",
    "knit": "вязаного трикотажа",
    "lace": "кружевного полотна",
    "leather": "кожаного материала",
    "wool": "материала с шерстью",
    "cotton": "хлопкового материала",
    "linen": "льняного материала",
    "viscose": "вискозного материала",
    "polyester": "материала с полиэстером",
}


def _normalize(value: str) -> str:
    return " ".join((value or "").lower().replace("ё", "е").split())


def _get(chars: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = chars.get(_normalize(key), "").strip()
        if value:
            return value
    return ""


def _material_label(value: str) -> str:
    normalized = _normalize(value)
    for raw, label in MATERIAL_LABELS.items():
        if raw in normalized:
            return label
    if normalized:
        return "заявленного материала"
    return "комфортного материала"


def _clean_part(value: str) -> str:
    value = value.strip(" ,.;")
    if not value:
        return ""
    return value[0].lower() + value[1:]


def build_description_fallback(
    characteristics: str,
    product_name: str = "",
    product_category: str = "",
) -> str:
    """
    Собирает безопасное описание без LLM.

    Это не замена Qwen/Yandex, а страховка для слабого CPU: текст держит
    трёхблочную структуру, не добавляет спорные факты и попадает в целевой
    диапазон примерно 750-950 символов.
    """
    chars = parse_characteristics(characteristics)
    gender = _clean_part(_get(chars, "пол")) or "женский"
    length = _clean_part(_get(chars, "длина", "длина брюк/джинсов"))
    product_type = (
        _clean_part(_get(chars, "тип изделия", "модель джинс"))
        or _clean_part(product_category)
        or _clean_part(product_name)
        or "товар"
    )
    fit = _clean_part(_get(chars, "покрой", "посадка", "тип посадки"))
    material = _material_label(_get(chars, "материал", "состав"))

    first_parts = [gender]
    if length:
        first_parts.append(length)
    first_parts.append(product_type)
    if fit:
        first_parts.append(fit)
    first_block = " ".join(first_parts).replace("  ", " ")
    first_block = f"{first_block} из {material}"
    first_block = first_block[:1].upper() + first_block[1:]

    details = []
    sleeves = _clean_part(_get(chars, "тип рукава"))
    neckline = _clean_part(_get(chars, "вырез горловины"))
    fastener = _clean_part(_get(chars, "вид застежки", "вид застёжки"))
    pockets = _clean_part(_get(chars, "тип карманов"))
    decor = _clean_part(_get(chars, "декоративные элементы", "конструктивные элементы"))
    pattern = _clean_part(_get(chars, "рисунок", "принт"))

    if sleeves and "отсутств" not in sleeves:
        details.append(sleeves)
    if neckline:
        details.append(f"вырез {neckline}")
    if fastener and "отсутств" not in fastener:
        details.append(f"застежка {fastener}")
    elif fastener:
        details.append("без застежки")
    if pockets:
        details.append(f"карманы {pockets}")
    if decor and "отсутств" not in decor:
        details.append(decor)
    elif decor:
        details.append("без декоративных элементов")
    if pattern and pattern not in {"нет", "без рисунка", "без принта"}:
        details.append(f"рисунок {pattern}")

    if details:
        second_block = ". ".join(part[:1].upper() + part[1:] for part in details[:5])
    else:
        second_block = "Лаконичная конструкция без лишних деталей сохраняет аккуратный силуэт"

    style_block = (
        f"Сочетай {product_type} с базовой футболкой, рубашкой oversize, широкими джинсами "
        "или юбкой миди, чтобы собрать расслабленный casual-аутфит на каждый день. "
        "Для более собранного образа добавь жакет, минималистичные аксессуары и обувь на "
        "устойчивой подошве. Такая вещь легко вписывается в гардероб, поддерживает "
        "многослойные сочетания и помогает быстро менять настроение образа от спокойного "
        "офисного до более выразительного вечернего. Носи её отдельно или комбинируй с "
        "контрастными фактурами, чтобы подчеркнуть форму, цвет и детали. В прохладную "
        "погоду дополни образ плотным верхним слоем, а в тёплый день оставь акцент на "
        "лёгкой посадке, свободе движения и чистых линиях силуэта."
    )

    text = f"{first_block} - {second_block} - {style_block}"
    return " ".join(text.split())
