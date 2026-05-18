"""
Клиент для работы с YandexGPT через REST API.

Этот модуль общается с YandexGPT напрямую через HTTP-запросы,
без использования тяжёлого пакета yandexcloud и gRPC.
Это делает установку быстрой и простой на любой системе.

Реализует два класса:
1. YandexGPTChat -- генерация текстов (замена ChatYandexGPT)
2. YandexEmbeddings -- создание эмбеддингов (замена YandexGPTEmbeddings)

Оба класса совместимы с интерфейсами LangChain
и могут использоваться в RAG-конвейере.

Документация Yandex Foundation Models API:
    https://yandex.cloud/ru/docs/foundation-models/
"""

import httpx
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, AIMessage
from langchain_core.outputs import ChatResult, ChatGeneration




class YandexGPTChat(BaseChatModel):
    """
    Языковая модель YandexGPT, работающая через REST API.

    Принимает список сообщений (системное + пользовательское)
    и возвращает сгенерированный текст.

    Атрибуты:
        api_key   -- секретный ключ API Yandex Cloud
        folder_id -- идентификатор каталога в Yandex Cloud
        model_uri -- полный URI модели (gpt://folder_id/model/version)
        temperature -- параметр креативности (0.0 = строго, 1.0 = творчески)
        max_tokens  -- максимальная длина ответа в токенах
    """

    api_key: str
    folder_id: str
    model_uri: str
    temperature: float = 0.7
    max_tokens: int = 2000

    @property
    def _llm_type(self) -> str:
        return "yandexgpt"

    def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        """
        Синхронная генерация текста через YandexGPT REST API.

        Преобразует LangChain-сообщения в формат Yandex API,
        отправляет запрос и возвращает результат.
        """

        # Преобразуем сообщения LangChain в формат Yandex API.
        # В Yandex API используется ключ "text" вместо "content".
        yandex_messages = []
        for msg in messages:
            role = "system" if msg.type == "system" else "user"
            yandex_messages.append({"role": role, "text": msg.content})

        # Формируем тело запроса
        request_body = {
            "modelUri": self.model_uri,
            "completionOptions": {
                "stream": False,
                "temperature": self.temperature,
                "maxTokens": str(self.max_tokens),
            },
            "messages": yandex_messages,
        }

        # Заголовки авторизации: используем API-ключ
        headers = {
            "Authorization": f"Api-Key {self.api_key}",
            "Content-Type": "application/json",
            "x-folder-id": self.folder_id,
        }

        # Отправляем запрос к Yandex API
        response = httpx.post(
            YANDEX_COMPLETION_URL,
            json=request_body,
            headers=headers,
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()

        # Извлекаем текст ответа из структуры Yandex API
        result_text = data["result"]["alternatives"][0]["message"]["text"]

        ai_message = AIMessage(content=result_text)
        generation = ChatGeneration(message=ai_message)
        return ChatResult(generations=[generation])


class YandexEmbeddings(Embeddings):
    """
    Модель эмбеддингов YandexGPT через REST API.

    Превращает текст в числовой вектор, который используется
    для поиска похожих фрагментов в базе знаний ChromaDB.

    Yandex предоставляет две модели эмбеддингов:
    - text-search-doc -- для индексации документов
    - text-search-query -- для поисковых запросов

    Атрибуты:
        api_key   -- секретный ключ API Yandex Cloud
        folder_id -- идентификатор каталога в Yandex Cloud
    """

    def __init__(self, api_key: str, folder_id: str) -> None:
        self.api_key = api_key
        self.folder_id = folder_id

    def _get_embedding(self, text: str, model_type: str = "doc") -> list[float]:
        """
        Получает вектор эмбеддинга для одного текста.

        Аргументы:
            text       -- текст для векторизации
            model_type -- тип модели: "doc" для документов,
                          "query" для поисковых запросов
        """
        model_uri = f"emb://{self.folder_id}/text-search-{model_type}/latest"

        headers = {
            "Authorization": f"Api-Key {self.api_key}",
            "Content-Type": "application/json",
            "x-folder-id": self.folder_id,
        }

        response = httpx.post(
            YANDEX_EMBEDDING_URL,
            json={"modelUri": model_uri, "text": text},
            headers=headers,
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()

        return data["embedding"]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """
        Создаёт эмбеддинги для списка документов.

        Используется при добавлении документов в базу знаний.
        Каждый текст превращается в вектор с помощью модели
        text-search-doc, оптимизированной для индексации.
        """
        result = []
        for text in texts:
            embedding = self._get_embedding(text, model_type="doc")
            result.append(embedding)
        return result

    def embed_query(self, text: str) -> list[float]:
        """
        Создаёт эмбеддинг для поискового запроса.

        Используется при поиске по базе знаний.
        Применяется модель text-search-query, оптимизированная
        для сопоставления запросов с документами.
        """
        return self._get_embedding(text, model_type="query")
