"""
Модуль с описанием структур данных (схем) для API.

Каждая схема задаёт формат входящего запроса или исходящего ответа.
Используется библиотека Pydantic, которая автоматически проверяет
типы полей, подставляет значения по умолчанию и формирует
понятные сообщения об ошибках, если клиент прислал некорректные данные.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel


class TaskType(str, Enum):
    """
    Перечисление типов задач, которые умеет выполнять система.

    Каждое значение соответствует отдельному сценарию работы:
        DESCRIPTION -- генерация описания товара для карточки
        REVIEW      -- подготовка ответа на отзыв покупателя
        QUESTION    -- формирование ответа на вопрос покупателя
        COMPLAINT   -- составление ответа на жалобу покупателя
    """

    DESCRIPTION = "description"
    REVIEW = "review"
    QUESTION = "question"
    COMPLAINT = "complaint"


class GenerateRequest(BaseModel):
    """
    Схема входящего запроса на генерацию текста.

    Обязательные поля:
        task_type  -- тип задачи из перечисления TaskType
        input_text -- основной текст запроса (характеристики товара,
                      текст отзыва, вопрос или жалоба)

    Необязательные поля (можно не передавать):
        product_name       -- название товара (актуально для описаний)
        product_category   -- категория товара (актуально для описаний)
        additional_context -- любая дополнительная информация,
                              которая поможет сгенерировать более
                              точный ответ
    """

    task_type: TaskType
    input_text: str
    product_name: Optional[str] = None
    product_category: Optional[str] = None
    additional_context: Optional[str] = None


class GenerateResponse(BaseModel):
    """
    Схема ответа после генерации текста.

    Поля:
        result    -- сгенерированный текст (описание, ответ и т.д.)
        sources   -- список имён файлов из базы знаний, которые
                     были использованы как контекст при генерации
        task_type -- тип задачи, чтобы клиент мог понять,
                     к какому разделу относится ответ
        validation_score  -- оценка валидатора для описаний товаров
        validation_issues -- найденные ошибки/предупреждения валидатора
    """

    result: str
    sources: list[str] = []
    task_type: TaskType
    validation_score: Optional[float] = None
    validation_issues: list[str] = []


class UploadResponse(BaseModel):
    """
    Схема ответа после загрузки документа в базу знаний.

    Поля:
        message      -- сообщение о результате (успех или ошибка)
        filename     -- имя загруженного файла
        chunks_count -- на сколько фрагментов был разбит документ
                        при индексации в векторном хранилище
    """

    message: str
    filename: str
    chunks_count: int


class KnowledgeFile(BaseModel):
    """
    Описание одного файла в базе знаний.

    Поля:
        filename -- имя файла (например, brand_guidelines.txt)
        size_kb  -- размер файла в килобайтах
    """

    filename: str
    size_kb: float


class KnowledgeListResponse(BaseModel):
    """
    Схема ответа со списком всех файлов базы знаний.

    Поля:
        files -- список файлов с именами и размерами
        total -- общее количество файлов
    """

    files: list[KnowledgeFile]
    total: int
