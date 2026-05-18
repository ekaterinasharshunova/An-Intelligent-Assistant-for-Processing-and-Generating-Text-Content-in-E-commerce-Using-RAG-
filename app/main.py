"""
Точка входа веб-приложения.

Этот файл создаёт и настраивает экземпляр FastAPI-приложения.
При запуске сервера командой uvicorn именно этот модуль
является стартовым: uvicorn app.main:app

Здесь выполняются три основные задачи:
1. Создание приложения FastAPI с заголовком и описанием
2. Подключение CORS-middleware для работы с браузером
3. Подключение API-маршрутов и раздача статических файлов фронтенда
"""

import sys
from pathlib import Path


def _configure_utf8_stdio() -> None:
    """Make Windows/IDE launches tolerant to Cyrillic paths and log lines."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_configure_utf8_stdio()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router

# Создаём экземпляр приложения FastAPI.
# Заголовок и описание отображаются на странице документации
# по адресу /docs после запуска сервера.
app = FastAPI(
    title="ИИ-Ассистент для E-Commerce",
    description="Интеллектуальный ассистент для работы с текстами в электронной коммерции",
    version="1.0.0",
)

# Подключаем CORS (Cross-Origin Resource Sharing).
# Это нужно, чтобы браузер разрешал фронтенду
# отправлять запросы к серверу. Без этой настройки
# браузер блокирует запросы по соображениям безопасности.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Подключаем группу API-маршрутов из модуля routes
app.include_router(router)

# Раздача файлов фронтенда (HTML, CSS, JavaScript).
# FastAPI отдаёт содержимое папки frontend как статические файлы.
# Параметр html=True означает, что при обращении к корню сайта
# будет отдан файл index.html.
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
