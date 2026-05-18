"""
Запуск приложения для обычной проверки в браузере.

Важно: reload выключен намеренно. При --reload uvicorn следит за папкой
проекта, а RAG/ChromaDB может записывать служебные файлы во время генерации.
Это иногда обрывает запрос /api/generate в Chrome.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)


def main() -> None:
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
    )


if __name__ == "__main__":
    main()
