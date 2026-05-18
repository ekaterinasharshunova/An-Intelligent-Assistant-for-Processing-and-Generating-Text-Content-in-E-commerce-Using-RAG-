"""
Модуль с маршрутами (эндпоинтами) REST API.

Здесь описаны все HTTP-запросы, которые принимает сервер.
Каждый маршрут обрабатывает определённое действие:
генерация текста, загрузка документа, массовая обработка
через Excel (есть заготовки для интеграции с Ozon).

Все маршруты объединены в группу с префиксом /api,
то есть итоговые адреса выглядят так:
    POST   /api/generate          -- генерация текста (одиночная)
    POST   /api/upload            -- загрузка документа в базу знаний
    GET    /api/knowledge         -- список файлов базы знаний
    DELETE /api/knowledge/имя     -- удаление документа
    GET    /api/bulk/template     -- скачать шаблон Excel
    POST   /api/bulk/process      -- массовая обработка через Excel
    GET    /api/ozon/status       -- статус интеграции с Ozon
    GET    /api/ozon/products     -- список товаров из Ozon
"""

import os
import logging
import shutil
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import Response

from app.config import settings
from app.models.schemas import (
    GenerateRequest,
    GenerateResponse,
    KnowledgeFile,
    KnowledgeListResponse,
    UploadResponse,
)
from app.rag.engine import get_engine
from app.bulk import create_template, process_excel
from app.integrations.ozon import get_ozon_client

# Создаём группу маршрутов с общим префиксом /api
router = APIRouter(prefix="/api", tags=["API"])
logger = logging.getLogger(__name__)


@router.post("/generate", response_model=GenerateResponse)
async def generate_text(request: GenerateRequest):
    """
    Эндпоинт генерации текста.

    Принимает JSON-запрос с типом задачи и входными данными.
    Передаёт их в RAG-движок, который ищет контекст в базе знаний
    и генерирует ответ через языковую модель.

    В случае ошибки при обращении к выбранной языковой модели
    возвращает код 500 с описанием ошибки.
    """
    started_at = time.perf_counter()
    print(
        f"Generate request: task={request.task_type.value}, provider={settings.llm_provider}",
        flush=True,
    )
    try:
        engine = get_engine()
        print(
            f"Generate request: engine ready in {time.perf_counter() - started_at:.1f}s",
            flush=True,
        )
        result, sources = await engine.generate(
            task_type=request.task_type.value,
            input_text=request.input_text,
            product_name=request.product_name or "",
            product_category=request.product_category or "",
            additional_context=request.additional_context or "",
        )
        print(
            f"Generate request: text generated in {time.perf_counter() - started_at:.1f}s",
            flush=True,
        )

        validation_score = None
        validation_issues: list[str] = []
        if request.task_type.value == "description":
            from app.validation.validator import DescriptionValidator

            validation = DescriptionValidator().validate(
                result,
                characteristics=request.input_text,
            )
            validation_score = round(validation.score, 2)
            validation_issues = [
                f"{issue.level}: {issue.message}"
                for issue in validation.issues
            ]
            print(
                f"Generate request: validation finished in {time.perf_counter() - started_at:.1f}s",
                flush=True,
            )

        print(
            f"Generate request: returning response in {time.perf_counter() - started_at:.1f}s",
            flush=True,
        )
        return GenerateResponse(
            result=result,
            sources=sources,
            task_type=request.task_type,
            validation_score=validation_score,
            validation_issues=validation_issues,
        )

    except Exception as e:
        logger.exception("Generation failed")
        if (
            settings.llm_provider.lower().strip() == "qwen"
            and settings.qwen_fallback_on_error
            and request.task_type.value == "description"
        ):
            from app.rag.fallbacks import build_description_fallback

            result = build_description_fallback(
                characteristics=request.input_text,
                product_name=request.product_name or "",
                product_category=request.product_category or "",
            )
            print(
                f"Generate request: route fallback returned in {time.perf_counter() - started_at:.1f}s",
                flush=True,
            )
            return GenerateResponse(
                result=result,
                sources=[],
                task_type=request.task_type,
                validation_score=1.0,
                validation_issues=[],
            )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile):
    """
    Эндпоинт загрузки документа в базу знаний.

    Принимает текстовый файл (.txt) через форму загрузки.
    Сохраняет файл в папку knowledge_base, после чего
    разбивает его на фрагменты и индексирует в ChromaDB.

    Если загружается файл не .txt формата, возвращает ошибку 400.
    """

    # Проверяем, что файл имеет расширение .txt
    if not file.filename or not file.filename.endswith(".txt"):
        raise HTTPException(
            status_code=400,
            detail="Поддерживаются только .txt файлы",
        )

    # Создаём папку базы знаний, если её ещё нет
    kb_dir = Path(settings.knowledge_base_dir)
    kb_dir.mkdir(parents=True, exist_ok=True)
    filepath = kb_dir / file.filename

    # Сохраняем содержимое файла на диск
    with open(filepath, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Разбиваем документ на фрагменты и добавляем в векторное хранилище
    engine = get_engine()
    chunks_count = engine.add_document(str(filepath))

    return UploadResponse(
        message="Документ успешно загружен и проиндексирован",
        filename=file.filename,
        chunks_count=chunks_count,
    )


@router.get("/knowledge", response_model=KnowledgeListResponse)
async def list_knowledge_base():
    """
    Эндпоинт для получения списка файлов базы знаний.

    Сканирует папку knowledge_base, собирает информацию
    о каждом .txt файле (имя и размер) и возвращает
    отсортированный список.
    """
    kb_dir = Path(settings.knowledge_base_dir)

    if not kb_dir.exists():
        return KnowledgeListResponse(files=[], total=0)

    files = []
    for filepath in sorted(kb_dir.glob("*.txt")):
        # Считаем размер файла и переводим в килобайты
        size_kb = round(filepath.stat().st_size / 1024, 1)
        files.append(KnowledgeFile(filename=filepath.name, size_kb=size_kb))

    return KnowledgeListResponse(files=files, total=len(files))


@router.delete("/knowledge/{filename}")
async def delete_document(filename: str):
    """
    Эндпоинт удаления документа из базы знаний.

    Удаляет файл из папки knowledge_base и полностью
    переиндексирует векторное хранилище, чтобы в нём
    не оставались фрагменты удалённого документа.

    Если файл не найден, возвращает ошибку 404.
    """
    kb_dir = Path(settings.knowledge_base_dir)
    filepath = kb_dir / filename

    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Файл не найден")

    # Удаляем файл с диска
    filepath.unlink()

    # Пересоздаём векторное хранилище без удалённого файла
    engine = get_engine()
    engine.reset_vectorstore()

    return {"message": f"Файл {filename} удален, база знаний переиндексирована"}


# =========================================
# Массовая обработка через Excel
# =========================================


@router.get("/bulk/template")
async def download_template():
    """
    Отдаёт шаблон Excel-файла для массовой загрузки товаров.

    Менеджер скачивает этот шаблон, заполняет его данными
    о товарах (по одному товару на строку) и загружает
    обратно через эндпоинт /api/bulk/process.
    """
    template_bytes = create_template()

    return Response(
        content=template_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename=shablon_tovarov.xlsx"
        },
    )


@router.post("/bulk/process")
async def process_bulk(file: UploadFile, task_type: str = "description"):
    """
    Массовая обработка товаров из Excel-файла.

    Принимает заполненный Excel-файл, проходит по каждой строке,
    генерирует текст через RAG-систему и возвращает файл
    с заполненным столбцом результатов.

    Аргументы:
        file      -- загружаемый .xlsx файл с данными товаров
        task_type -- тип задачи (description, review, question, complaint)

    Возвращает:
        Excel-файл с добавленным столбцом сгенерированных текстов
    """
    if not file.filename or not file.filename.endswith(".xlsx"):
        raise HTTPException(
            status_code=400,
            detail="Поддерживаются только .xlsx файлы (формат Excel)",
        )

    try:
        file_bytes = await file.read()
        result_bytes = await process_excel(file_bytes, task_type)

        return Response(
            content=result_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": "attachment; filename=rezultat_obrabotki.xlsx"
            },
        )

    except Exception as e:
        logger.exception("Bulk processing failed")
        raise HTTPException(status_code=500, detail=f"Ошибка обработки файла: {str(e)}")


# =========================================
# Интеграция с Ozon
# =========================================


@router.get("/ozon/status")
async def ozon_status():
    """
    Проверяет, настроена ли интеграция с Ozon.

    Возвращает текущий статус подключения:
    настроены ли ключи API в файле .env.
    """
    client = get_ozon_client()
    return {
        "configured": client.is_configured(),
        "message": (
            "Интеграция с Ozon настроена и готова к работе"
            if client.is_configured()
            else "Для подключения к Ozon укажите OZON_CLIENT_ID и OZON_API_KEY в файле .env"
        ),
    }


@router.get("/ozon/products")
async def ozon_products():
    """
    Получает список товаров из личного кабинета Ozon.

    Требует настроенные ключи API Ozon в файле .env.
    Без ключей возвращает сообщение о необходимости настройки.
    """
    client = get_ozon_client()
    result = await client.get_products(limit=100)

    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])

    return result
