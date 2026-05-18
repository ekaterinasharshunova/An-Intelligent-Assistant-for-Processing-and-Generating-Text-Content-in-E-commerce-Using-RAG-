"""
Модуль конфигурации приложения.

Здесь описаны все настройки, которые нужны для работы системы.
Значения считываются из файла .env, который лежит в корне проекта.
Если файла .env нет или какого-то параметра в нём не указано,
берётся значение по умолчанию, прописанное ниже.

Система поддерживает две языковые модели на выбор:
- YandexGPT (облачная модель Яндекса)
- Qwen с локальным LoRA-адаптером

Выбор модели определяется параметром LLM_PROVIDER в файле .env.
"""

import os
from pathlib import Path

from pydantic_settings import BaseSettings


def _runtime_cache_root() -> Path:
    """
    Возвращает папку для runtime-файлов приложения.

    ChromaDB активно пишет sqlite/bin-файлы при индексации. Если хранить их
    внутри проекта и запускать uvicorn с --reload, сервер может перезапуститься
    прямо во время /api/generate. Поэтому runtime-кэш по умолчанию вынесен из
    папки с кодом.
    """
    candidates = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "AI_Assistant_ECommerce")

    system_drive = os.environ.get("SystemDrive", "C:")
    if system_drive:
        candidates.append(Path(system_drive + "\\AI_Assistant_ECommerce_cache"))

    candidates.append(Path.home() / ".cache" / "AI_Assistant_ECommerce")
    for candidate in candidates:
        if not str(candidate).strip():
            continue
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        except OSError:
            continue

    fallback = Path.cwd() / "data" / "runtime_cache"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _default_chroma_persist_dir() -> str:
    return str(_runtime_cache_root() / "chroma_db")


def _is_legacy_project_chroma_dir(value: str) -> bool:
    normalized = value.strip().replace("\\", "/").rstrip("/")
    return normalized in {"./data/chroma_db", "data/chroma_db"}


class Settings(BaseSettings):
    """
    Класс настроек приложения.

    Наследуется от BaseSettings библиотеки pydantic-settings,
    что даёт автоматическое чтение переменных окружения из файла .env.
    """

    # Выбор провайдера языковой модели: "yandex" или "qwen".
    # Определяет, какая нейросеть будет использоваться
    # для генерации текстов.
    llm_provider: str = "yandex"
    temperature: float = 0.35
    max_tokens: int = 2500

    # Настройки YandexGPT (Yandex Cloud Foundation Models).
    # Для работы нужны: идентификатор ключа, секретный ключ
    # и идентификатор каталога в Yandex Cloud.
    yandex_api_key_id: str = ""
    yandex_api_key_secret: str = ""
    yandex_folder_id: str = ""
    yandex_model: str = "yandexgpt-lite/latest"

    # Настройки локальной Qwen-модели.
    # Архив final_model содержит LoRA-адаптер, поэтому отдельно нужен
    # базовый чекпойнт Qwen/Qwen2.5-1.5B-Instruct.
    qwen_base_model: str = "Qwen/Qwen2.5-1.5B-Instruct"
    qwen_adapter_path: str = "../final_model/final_model"
    qwen_use_adapter: bool = False
    qwen_device: str = "auto"
    qwen_max_new_tokens: int = 350
    qwen_max_time_seconds: int = 180
    qwen_fallback_on_error: bool = True
    qwen_temperature: float = 0.35
    qwen_top_p: float = 0.9

    # Настройки эмбеддингов для RAG.
    # auto: использовать Yandex при наличии ключей, иначе локальный hash fallback.
    # yandex: использовать Yandex text-search-doc/text-search-query.
    # local: полностью локальные детерминированные эмбеддинги без сетевых запросов.
    embeddings_provider: str = "auto"
    local_embedding_dimensions: int = 384
    retrieval_top_k: int = 12
    retrieval_context_k: int = 7

    # Общие настройки хранилища и базы знаний
    chroma_persist_dir: str = _default_chroma_persist_dir()
    knowledge_base_dir: str = "./data/knowledge_base"
    chunk_size: int = 1400
    chunk_overlap: int = 250

    # Настройки интеграции с Ozon (необязательные)
    ozon_client_id: str = ""
    ozon_api_key: str = ""

    # Указываем, из какого файла читать переменные окружения
    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @property
    def resolved_chroma_persist_dir(self) -> str:
        """
        Абсолютный путь к ChromaDB.

        Старое значение ./data/chroma_db специально перенаправляется в runtime
        cache: многие пользователи запускают проект с --reload, и запись ChromaDB
        в watched-папку обрывает долгие запросы генерации.
        """
        value = (self.chroma_persist_dir or "").strip()
        if not value or _is_legacy_project_chroma_dir(value):
            return _default_chroma_persist_dir()

        path = Path(value).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        return str(path)


settings = Settings()
