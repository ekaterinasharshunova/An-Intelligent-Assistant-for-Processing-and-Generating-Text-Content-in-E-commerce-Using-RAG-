import unittest

from app.rag.fallbacks import build_description_fallback
from app.rag.output_guard import description_output_needs_fallback
from app.validation.validator import DescriptionValidator


class FallbackDescriptionTest(unittest.TestCase):
    def test_single_dash_qwen_output_needs_fallback(self):
        self.assertTrue(description_output_needs_fallback("-"))

    def test_valid_three_block_output_does_not_need_fallback(self):
        description = (
            "Long dress from smooth woven fabric with a relaxed silhouette and soft everyday line - "
            "Floral pattern, neat neckline and clean construction keep the piece easy to style - "
            "Wear it with sandals, a denim jacket or minimal accessories for a calm daily outfit"
        )

        self.assertFalse(description_output_needs_fallback(description))

    def test_fallback_description_is_long_and_valid(self):
        characteristics = (
            "Пол: женский, Тип изделия: жакет-кимоно, Покрой: свободного кроя, "
            "Материал: woven, Тип рукава: длинные свободные рукава, "
            "Вид застежки: отсутствует, Декоративные элементы: отсутствуют, "
            "Рисунок: жаккардовый узор"
        )
        text = build_description_fallback(characteristics)
        no_space_len = len(text.replace(" ", ""))
        words_count = len(text.split())
        validation = DescriptionValidator().validate(text, characteristics)

        self.assertGreaterEqual(no_space_len, 700)
        self.assertLessEqual(no_space_len, 980)
        self.assertGreaterEqual(words_count, 105)
        self.assertLessEqual(words_count, 155)
        self.assertGreaterEqual(validation.score, 0.85)


if __name__ == "__main__":
    unittest.main()
