"""
Ядро RAG-системы (Retrieval-Augmented Generation).

Модуль загружает текстовую базу знаний, индексирует её в ChromaDB,
ищет релевантные фрагменты и передаёт найденный контекст в выбранную
языковую модель. Поддерживаются YandexGPT и локальная Qwen-модель
с LoRA-адаптером.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.document_loaders import TextLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.rag.output_guard import description_output_needs_fallback
from app.rag.prompts import SYSTEM_PROMPTS, USER_PROMPT_TEMPLATES


TOKEN_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)

DESCRIPTION_SOURCE_BOOSTS = {
    "description_template.txt": 0.75,
    "brand_guidelines.txt": 0.55,
    "fine_tuning_examples.txt": 0.45,
    "fashion_glossary.txt": 0.25,
}

REVIEW_SOURCE_BOOSTS = {
    "review_response_guidelines.txt": 0.75,
    "brand_guidelines.txt": 0.45,
}

YANDEX_PLACEHOLDER_MARKERS = (
    "ваш",
    "секрет",
    "ключ",
    "folder-id",
    "your",
    "placeholder",
    "...",
)


def _normalize_name(value: str) -> str:
    value = value.lower().strip()
    return re.sub(r"[^a-z0-9_]+", "_", value)


def _tokenize(text: str) -> set[str]:
    return {
        token
        for token in TOKEN_RE.findall(text.lower().replace("ё", "е"))
        if len(token) > 2
    }


def _keyword_overlap(query: str, text: str) -> float:
    query_tokens = _tokenize(query)
    if not query_tokens:
        return 0.0

    text_tokens = _tokenize(text)
    if not text_tokens:
        return 0.0

    overlap = len(query_tokens & text_tokens)
    return overlap / math.sqrt(len(query_tokens))


def _looks_like_real_yandex_value(value: str) -> bool:
    value = (value or "").strip()
    if not value:
        return False
    lowered = value.lower()
    if any(marker in lowered for marker in YANDEX_PLACEHOLDER_MARKERS):
        return False
    try:
        value.encode("ascii")
    except UnicodeEncodeError:
        return False
    return len(value) >= 8


def _has_yandex_embedding_credentials() -> bool:
    return (
        _looks_like_real_yandex_value(settings.yandex_api_key_secret)
        and _looks_like_real_yandex_value(settings.yandex_folder_id)
    )


def _create_llm():
    """
    Создаёт экземпляр языковой модели по LLM_PROVIDER.
    """
    provider = settings.llm_provider.lower().strip()

    if provider == "yandex":
        from app.rag.yandex_client import YandexGPTChat

        model_uri = f"gpt://{settings.yandex_folder_id}/{settings.yandex_model}"
        return YandexGPTChat(
            api_key=settings.yandex_api_key_secret,
            folder_id=settings.yandex_folder_id,
            model_uri=model_uri,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )

    if provider == "qwen":
        from app.rag.qwen_client import QwenLocalChat

        return QwenLocalChat(
            base_model=settings.qwen_base_model,
            adapter_path=settings.qwen_adapter_path,
            use_adapter=settings.qwen_use_adapter,
            device=settings.qwen_device,
            temperature=settings.qwen_temperature,
            top_p=settings.qwen_top_p,
            max_new_tokens=settings.qwen_max_new_tokens,
            max_time_seconds=settings.qwen_max_time_seconds,
        )

    raise ValueError(
        f"Неизвестный LLM_PROVIDER={settings.llm_provider!r}. "
        "Поддерживаются значения: yandex, qwen."
    )


def _resolve_embeddings_provider() -> str:
    provider = settings.embeddings_provider.lower().strip()
    if provider == "auto":
        if settings.llm_provider.lower().strip() == "qwen":
            return "local"
        if _has_yandex_embedding_credentials():
            return "yandex"
        return "local"

    if provider not in {"yandex", "local"}:
        raise ValueError(
            f"Неизвестный EMBEDDINGS_PROVIDER={settings.embeddings_provider!r}. "
            "Поддерживаются значения: auto, yandex, local."
        )

    if provider == "yandex" and not _has_yandex_embedding_credentials():
        raise ValueError(
            "EMBEDDINGS_PROVIDER=yandex, но YANDEX_API_KEY_SECRET или "
            "YANDEX_FOLDER_ID не заполнены настоящими значениями. "
            "Заполните Yandex-ключи или поставьте EMBEDDINGS_PROVIDER=local."
        )

    return provider


def _create_embeddings():
    """
    Создаёт модель эмбеддингов отдельно от генеративной LLM.

    Для Qwen можно оставить EMBEDDINGS_PROVIDER=auto: включится локальный
    fallback без сетевых запросов. Yandex embeddings используются только при
    EMBEDDINGS_PROVIDER=yandex или при LLM_PROVIDER=yandex с настоящими ключами.
    """
    provider = _resolve_embeddings_provider()

    if provider == "yandex":
        from app.rag.yandex_client import YandexEmbeddings

        return provider, YandexEmbeddings(
            api_key=settings.yandex_api_key_secret,
            folder_id=settings.yandex_folder_id,
        )

    from app.rag.local_embeddings import LocalHashEmbeddings

    return provider, LocalHashEmbeddings(
        dimensions=settings.local_embedding_dimensions,
    )


class RAGEngine:
    """
    Основной класс RAG-системы.

    Помимо векторного поиска используется лёгкий hybrid rerank:
    результаты ChromaDB пересортировываются по пересечению ключевых слов
    и приоритету источников. Для описаний сильнее поднимаются шаблон,
    tone of voice, glossary и эталонные примеры.
    """

    def __init__(self) -> None:
        self._embedding_provider, self._embeddings = _create_embeddings()
        self._llm = _create_llm()
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        self._collection_name = f"knowledge_base_{_normalize_name(self._embedding_provider)}"
        self._chroma_persist_dir = settings.resolved_chroma_persist_dir
        self._manifest_path = (
            Path(self._chroma_persist_dir)
            / f"{self._collection_name}_manifest.json"
        )
        self._vectorstore: Chroma | None = None
        self._init_vectorstore()

    def _init_vectorstore(self) -> None:
        Path(self._chroma_persist_dir).mkdir(parents=True, exist_ok=True)
        self._vectorstore = Chroma(
            collection_name=self._collection_name,
            embedding_function=self._embeddings,
            persist_directory=self._chroma_persist_dir,
        )

        manifest = self._build_manifest()
        stored_manifest = self._read_manifest()
        collection_is_empty = self._vectorstore._collection.count() == 0

        if collection_is_empty or manifest != stored_manifest:
            self._rebuild_vectorstore(manifest)

    def _build_manifest(self) -> dict:
        kb_dir = Path(settings.knowledge_base_dir)
        files = []

        if kb_dir.exists():
            for filepath in sorted(kb_dir.glob("*.txt")):
                content = filepath.read_bytes()
                files.append(
                    {
                        "name": filepath.name,
                        "size": len(content),
                        "sha256": hashlib.sha256(content).hexdigest(),
                    }
                )

        return {
            "embedding_provider": self._embedding_provider,
            "local_embedding_dimensions": settings.local_embedding_dimensions,
            "chunk_size": settings.chunk_size,
            "chunk_overlap": settings.chunk_overlap,
            "files": files,
        }

    def _read_manifest(self) -> dict | None:
        if not self._manifest_path.exists():
            return None
        try:
            return json.loads(self._manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _write_manifest(self, manifest: dict) -> None:
        self._manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self._manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _rebuild_vectorstore(self, manifest: dict | None = None) -> None:
        if self._vectorstore:
            try:
                self._vectorstore.delete_collection()
            except Exception:
                pass

        self._vectorstore = Chroma(
            collection_name=self._collection_name,
            embedding_function=self._embeddings,
            persist_directory=self._chroma_persist_dir,
        )
        self._load_initial_documents()
        self._write_manifest(manifest or self._build_manifest())

    def _load_initial_documents(self) -> None:
        kb_dir = Path(settings.knowledge_base_dir)
        if not kb_dir.exists():
            return

        for filepath in sorted(kb_dir.glob("*.txt")):
            self.add_document(str(filepath), update_manifest=False)

    def add_document(self, filepath: str, update_manifest: bool = True) -> int:
        """
        Загружает один текстовый файл, разбивает на фрагменты
        и добавляет в векторное хранилище.
        """
        loader = TextLoader(filepath, encoding="utf-8")
        documents = loader.load()
        source_name = Path(filepath).name
        for document in documents:
            document.metadata["source"] = source_name
            document.metadata["source_path"] = str(Path(filepath).resolve())

        chunks = self._splitter.split_documents(documents)

        if chunks:
            self._vectorstore.add_documents(chunks)

        if update_manifest:
            self._write_manifest(self._build_manifest())

        return len(chunks)

    def add_text(self, text: str, filename: str) -> int:
        """
        Добавляет произвольный текст в векторное хранилище.
        """
        doc = Document(page_content=text, metadata={"source": filename})
        chunks = self._splitter.split_documents([doc])

        if chunks:
            self._vectorstore.add_documents(chunks)

        return len(chunks)

    def _source_boosts(self, task_type: str) -> dict[str, float]:
        if task_type == "description":
            return DESCRIPTION_SOURCE_BOOSTS
        if task_type == "review":
            return REVIEW_SOURCE_BOOSTS
        return {"brand_guidelines.txt": 0.35}

    def _pinned_context(self, task_type: str) -> list[tuple[str, str]]:
        """
        Возвращает обязательный контекст для задач, где нельзя полагаться
        только на similarity search. Это защищает шаблон описания и tone of
        voice от случайного выпадения из RAG-контекста.
        """
        if task_type == "description":
            filenames = [
                "description_template.txt",
                "brand_guidelines.txt",
                "fashion_glossary.txt",
            ]
        elif task_type in {"review", "question", "complaint"}:
            filenames = [
                "review_response_guidelines.txt",
                "brand_guidelines.txt",
            ]
        else:
            filenames = []

        snippets: list[tuple[str, str]] = []
        kb_dir = Path(settings.knowledge_base_dir)
        for filename in filenames:
            filepath = kb_dir / filename
            if not filepath.exists():
                continue
            text = filepath.read_text(encoding="utf-8").strip()
            if text:
                snippets.append((text[:2500], filename))
        return snippets

    def retrieve(
        self,
        query: str,
        k: int | None = None,
        task_type: str = "description",
    ) -> list[tuple[str, str]]:
        """
        Hybrid retrieval: vector search + keyword/source rerank.
        """
        if self._vectorstore._collection.count() == 0:
            return []

        top_k = max(k or settings.retrieval_top_k, settings.retrieval_context_k)
        documents = self._vectorstore.similarity_search(query, k=top_k)
        boosts = self._source_boosts(task_type)

        ranked = []
        seen = set()
        for rank, document in enumerate(documents):
            source = document.metadata.get("source", "unknown")
            if (
                source == "fine_tuning_examples.txt"
                and "TARGET DESCRIPTION:" not in document.page_content
            ):
                continue

            key = (source, document.page_content[:200])
            if key in seen:
                continue
            seen.add(key)

            vector_rank_score = 1.0 / (rank + 1)
            keyword_score = _keyword_overlap(query, document.page_content)
            source_score = boosts.get(source, 0.0)
            total_score = vector_rank_score + keyword_score + source_score
            ranked.append((total_score, document, source))

        ranked.sort(key=lambda item: item[0], reverse=True)
        return [
            (document.page_content, source)
            for _, document, source in ranked[: settings.retrieval_context_k]
        ]

    def _build_retrieval_query(
        self,
        task_type: str,
        input_text: str,
        product_name: str,
        product_category: str,
        additional_context: str,
    ) -> str:
        parts = [
            product_name,
            product_category,
            input_text,
            additional_context,
        ]

        if task_type == "description":
            parts.extend(
                [
                    "шаблон описания Befree",
                    "три блока описания товара",
                    "tone of voice befree",
                    "fashion glossary",
                    "эталонные описания",
                ]
            )
        elif task_type == "review":
            parts.extend(["ответ на отзыв", "клиентский сервис Befree"])

        return "\n".join(part for part in parts if part)

    async def generate(
        self,
        task_type: str,
        input_text: str,
        product_name: str = "",
        product_category: str = "",
        additional_context: str = "",
    ) -> tuple[str, list[str]]:
        """
        Генерация текста с использованием RAG.
        """
        if task_type not in SYSTEM_PROMPTS:
            raise ValueError(f"Неизвестный тип задачи: {task_type}")

        retrieval_query = self._build_retrieval_query(
            task_type=task_type,
            input_text=input_text,
            product_name=product_name,
            product_category=product_category,
            additional_context=additional_context,
        )
        retrieved = self.retrieve(retrieval_query, task_type=task_type)
        pinned = self._pinned_context(task_type)
        pinned_sources = {source for _, source in pinned}
        retrieved = pinned + [
            item for item in retrieved if item[1] not in pinned_sources
        ]

        context_text = "\n\n".join(
            f"[{source}]\n{chunk}" for chunk, source in retrieved
        )
        sources = []
        for _, source in retrieved:
            if source not in sources:
                sources.append(source)

        if not context_text.strip():
            context_text = "Нет дополнительного контекста в базе знаний."

        system_prompt = SYSTEM_PROMPTS[task_type]
        user_prompt = USER_PROMPT_TEMPLATES[task_type].format(
            context=context_text,
            input_text=input_text,
            product_name=product_name or "Не указано",
            product_category=product_category or "Не указана",
            additional_context=(
                f"\nДополнительная информация: {additional_context}"
                if additional_context
                else ""
            ),
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        try:
            response = await self._llm.ainvoke(messages)
            text = (response.content or "").strip()
            if text:
                if (
                    settings.llm_provider.lower().strip() == "qwen"
                    and settings.qwen_fallback_on_error
                    and task_type == "description"
                    and description_output_needs_fallback(text, input_text)
                ):
                    from app.rag.fallbacks import build_description_fallback

                    print(
                        "Qwen generation did not pass description format checks; using local fallback description.",
                        flush=True,
                    )
                    return build_description_fallback(
                        characteristics=input_text,
                        product_name=product_name,
                        product_category=product_category,
                    ), sources
                return text, sources
            raise RuntimeError("LLM вернула пустой ответ")
        except Exception:
            if (
                settings.llm_provider.lower().strip() == "qwen"
                and settings.qwen_fallback_on_error
                and task_type == "description"
            ):
                from app.rag.fallbacks import build_description_fallback

                print(
                    "Qwen generation failed or timed out; using local fallback description.",
                    flush=True,
                )
                return build_description_fallback(
                    characteristics=input_text,
                    product_name=product_name,
                    product_category=product_category,
                ), sources
            raise

    def reset_vectorstore(self) -> None:
        """
        Полная очистка и переиндексация базы знаний.
        """
        self._rebuild_vectorstore(self._build_manifest())


_engine: RAGEngine | None = None


def get_engine() -> RAGEngine:
    """Возвращает singleton-экземпляр RAG-движка."""
    global _engine
    if _engine is None:
        _engine = RAGEngine()
    return _engine
