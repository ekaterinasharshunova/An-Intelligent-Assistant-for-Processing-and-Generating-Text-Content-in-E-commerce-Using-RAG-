import unittest

from app.validation.fact_checker import parse_characteristics
from app.validation.validator import DescriptionValidator


class DescriptionValidatorTest(unittest.TestCase):
    def setUp(self):
        self.validator = DescriptionValidator()

    def test_bad_markdown_and_forbidden_words_fails(self):
        description = (
            "Здравствуйте!\n"
            "- **Длина:** средняя\n"
            "- **Тип изделия:** рубашка\n"
            "Не упустите идеальный выбор для маркетплейса Ozon!"
        )
        result = self.validator.validate(description, "Материал: denim cloth, Тип изделия: рубашка")

        self.assertLess(result.score, 0.4)
        self.assertGreaterEqual(len(result.errors), 3)

    def test_denim_ribbed_texture_fails(self):
        description = (
            "Женская рубашка свободного кроя из джинсовой ткани в рубчик - "
            "Короткие рукава и застежка на пуговицы - "
            "Сочетай рубашку с джинсами и базовой обувью"
        )
        characteristics = "Материал: denim cloth, Тип изделия: рубашка, Вид застежки: пуговицы"
        result = self.validator.validate(description, characteristics)

        categories = {issue.category for issue in result.errors}
        self.assertIn("material_texture_mismatch", categories)
        self.assertLess(result.score, 0.9)

    def test_sleeves_on_strap_top_fails(self):
        description = (
            "Короткий женский топ приталенного кроя из гладкой ткани - "
            "Длинные рукава и V-образный вырез - "
            "Сочетай топ с широкими брюками для повседневных образов"
        )
        characteristics = (
            "Тип изделия: топ, Вырез горловины: на бретельках, "
            "Материал: woven, Вид застежки: отсутствует"
        )
        result = self.validator.validate(description, characteristics)

        categories = {issue.category for issue in result.errors}
        self.assertIn("sleeve_mismatch", categories)

    def test_good_etalon_block_format_passes(self):
        description = (
            "- Широкие женские джинсы baggy fit свободного кроя из плотного хлопкового денима\n"
            "- Средняя посадка. Застежка на молнию спереди. Пять классических карманов без декоративных элементов\n"
            "- Сочетай широкие джинсы с базовой футболкой, рубашкой oversize или коротким жакетом. "
            "Добавь удобную обувь и собирай расслабленные повседневные луки"
        )
        characteristics = (
            "Пол: женский, Длина: длинный, Материал: denim cloth, Тип изделия: baggy, "
            "Вид застежки: молния, Декоративные элементы: отсутствуют"
        )
        result = self.validator.validate(description, characteristics)

        self.assertGreaterEqual(result.score, 0.85)
        self.assertLessEqual(len(result.warnings), 1)

    def test_one_line_three_block_format_passes(self):
        description = (
            "Короткий женский топ приталенного кроя из гладкой ткани - "
            "V-образный вырез и застежка на завязки. Без рукавов и декоративных элементов - "
            "Сочетай топ с широкими джинсами, рубашкой oversize или юбкой миди"
        )
        result = self.validator.validate(
            description,
            "Тип изделия: топ, Материал: woven, Вид застежки: завязки, Декоративные элементы: отсутствуют",
        )

        self.assertTrue(result.is_valid)
        self.assertGreaterEqual(result.score, 0.85)

    def test_structure_with_one_separator_fails(self):
        description = "Женская рубашка из денима - Сочетай её с джинсами"
        result = self.validator.validate(description, "Материал: denim cloth, Тип изделия: рубашка")

        self.assertIn("format", {issue.category for issue in result.errors})

    def test_excessive_exclamation_marks_is_error(self):
        description = "Женская рубашка из денима! - Застежка на пуговицы! - Сочетай с джинсами!"
        result = self.validator.validate(description, "Материал: denim cloth, Тип изделия: рубашка")

        self.assertIn("punctuation", {issue.category for issue in result.errors})

    def test_no_fastener_but_button_fails(self):
        description = (
            "Женский топ из гладкой ткани - "
            "Застежка на пуговицы спереди и округлый вырез - "
            "Сочетай топ с джинсами"
        )
        result = self.validator.validate(description, "Тип изделия: топ, Вид застежки: отсутствует, Материал: woven")

        self.assertIn("fastener_mismatch", {issue.category for issue in result.errors})

    def test_no_decor_but_embroidery_fails(self):
        description = (
            "Женская рубашка из денима - "
            "Застежка на пуговицы и вышивка на груди - "
            "Сочетай рубашку с базовыми брюками"
        )
        result = self.validator.validate(
            description,
            "Тип изделия: рубашка, Вид застежки: пуговицы, Материал: denim cloth, Декоративные элементы: отсутствуют",
        )

        self.assertIn("decor_mismatch", {issue.category for issue in result.errors})

    def test_jersey_with_denim_texture_fails(self):
        description = (
            "Женский лонгслив из джинсовой ткани - "
            "Длинные рукава и округлый вырез - "
            "Сочетай лонгслив с брюками"
        )
        result = self.validator.validate(description, "Тип изделия: лонгслив, Материал: jersey cloth")

        self.assertIn("material_texture_mismatch", {issue.category for issue in result.errors})

    def test_cotton_detail_with_denim_is_not_material_error(self):
        description = (
            "Женские джинсы baggy fit из плотного хлопкового денима - "
            "Застежка на молнию и хлопковая декоративная нитка на кармане - "
            "Сочетай джинсы с футболкой и жакетом"
        )
        result = self.validator.validate(
            description,
            "Тип изделия: baggy, Материал: denim cloth, Вид застежки: молния, Декоративные элементы: хлопковая нитка",
        )

        self.assertNotIn("material_mismatch", {issue.category for issue in result.issues})

    def test_parser_handles_missing_commas_between_fields(self):
        text = (
            "пол: женскийPlus size: нетДлина: короткийТип изделия: топ"
            "Вид застежки: шнуровкаВырез горловины: на бретельках"
        )
        parsed = parse_characteristics(text)

        self.assertEqual(parsed["пол"], "женский")
        self.assertEqual(parsed["длина"], "короткий")
        self.assertEqual(parsed["тип изделия"], "топ")
        self.assertEqual(parsed["вид застежки"], "шнуровка")


if __name__ == "__main__":
    unittest.main()
