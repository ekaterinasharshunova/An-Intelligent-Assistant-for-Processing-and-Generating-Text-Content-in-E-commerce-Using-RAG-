"""
Локальные детерминированные эмбеддинги для RAG fallback.

Этот класс не заменяет полноценную embedding-модель, но позволяет
запускать проект с Qwen без сетевых запросов и внешних API. Векторы
строятся через hashing bag-of-words: одинаковый текст всегда получает
одинаковое представление, а ChromaDB может искать похожие фрагменты.
"""

from __future__ import annotations

import hashlib
import math
import re

from langchain_core.embeddings import Embeddings


TOKEN_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)


class LocalHashEmbeddings(Embeddings):
    """
    Минимальная локальная embedding-модель без зависимостей.

    """

    def __init__(self, dimensions: int = 384) -> None:
        self.dimensions = dimensions

    def _tokenize(self, text: str) -> list[str]:
        return TOKEN_RE.findall(text.lower().replace("ё", "е"))

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = self._tokenize(text)

        if not tokens:
            return vector

        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector

        return [value / norm for value in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
