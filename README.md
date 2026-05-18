# ИИ-Ассистент для электронной коммерции

Интеллектуальная система генерации текстового контента для e-commerce.
Проект использует RAG (Retrieval-Augmented Generation), базу знаний
Befree, YandexGPT или локальную дообученную Qwen-модель.

## Что делает система

- Генерирует описания товаров по характеристикам и tone of voice Befree.
- Пишет ответы на отзывы, вопросы и жалобы покупателей.
- Обрабатывает Excel-файлы массово.
- Валидирует готовые описания без LLM: добавляет score и список найденных проблем.

## Архитектура

Менеджер вводит запрос в веб-интерфейсе или загружает Excel-файл.
FastAPI передаёт данные в RAG-движок. Движок ищет релевантные фрагменты
в ChromaDB, добавляет контекст из базы знаний и отправляет промпт
в выбранную языковую модель. Для описаний результат дополнительно
проверяется валидатором.

    Браузер
        |
        v
    FastAPI
        |
        v
    RAG-движок (LangChain + ChromaDB)
        |
        +-- YandexGPT или Qwen fine-tuned
        +-- База знаний Befree
        +-- Валидатор описаний

## Технологический стек

Backend: Python 3.12, FastAPI, Pydantic  
RAG: LangChain, ChromaDB, hybrid rerank  
LLM: YandexGPT или Qwen/Qwen2.5-1.5B-Instruct + LoRA adapter  
Эмбеддинги: Yandex text-search или локальный hash fallback  
Frontend: HTML5, CSS3, JavaScript

## Структура проекта

    app/
        main.py
        config.py
        api/routes.py
        bulk.py
        models/schemas.py
        rag/
            engine.py
            prompts.py
            yandex_client.py
            qwen_client.py
            local_embeddings.py
        validation/
            result.py
            rules.py
            fact_checker.py
            validator.py
    data/knowledge_base/
    frontend/
    tests/
    requirements.txt
    requirements-qwen.txt
    .env.example

## Настройка LLM

Скопируйте `.env.example` в `.env`.

Для YandexGPT:

    LLM_PROVIDER=yandex
    YANDEX_API_KEY_SECRET=...
    YANDEX_FOLDER_ID=...

Для Qwen:

    pip install -r requirements-qwen.txt
    python scripts/prepare_qwen.py

    LLM_PROVIDER=qwen
    QWEN_BASE_MODEL=Qwen/Qwen2.5-1.5B-Instruct
    QWEN_ADAPTER_PATH=../final_model/final_model
    QWEN_USE_ADAPTER=false
    QWEN_MAX_NEW_TOKENS=350
    QWEN_MAX_TIME_SECONDS=180
    QWEN_FALLBACK_ON_ERROR=true

`QWEN_USE_ADAPTER=false` -- быстрый режим для слабого CPU. Если нужно именно
проверить дообученный LoRA-адаптер, поставьте `true`, но генерация будет медленнее.
При ошибке или слишком долгой локальной генерации для описаний включается
локальный fallback: он собирает безопасное описание без LLM и не даёт запросу
висеть бесконечно.

`QWEN_ADAPTER_PATH` должен указывать на распакованную папку, где лежат
`adapter_config.json` и `adapter_model.safetensors`.

Если проект лежит в папке с кириллицей, Qwen-адаптер автоматически
копируется в ASCII-cache внутри `%LOCALAPPDATA%\AI_Assistant_ECommerce`.
Это нужно для стабильной работы `transformers` на Windows.

`final_model.zip` содержит только LoRA-адаптер. Базовая модель Qwen
скачивается отдельно при первом запуске или заранее командой
`python scripts/prepare_qwen.py`. По умолчанию скрипт сохраняет базовую
модель в `C:\qwen_base\Qwen2.5-1.5B-Instruct` и печатает строку
`QWEN_BASE_MODEL=...`, которую нужно добавить в `.env`.

## RAG

В базе знаний лежат обновлённые файлы:

- `brand_guidelines.txt`
- `description_template.txt`
- `fashion_glossary.txt`
- `review_response_guidelines.txt`
- `fine_tuning_examples.txt`

RAG автоматически переиндексирует ChromaDB, если изменился состав или
содержимое файлов базы знаний, настройки chunk size/overlap или провайдер
эмбеддингов.

## Валидатор

Валидатор работает без сетевых запросов и без LLM. Он проверяет:

- markdown, списки, заголовки и структуру блоков;
- запрещённые слова, приветствия, артикулы, эмодзи и восклицания;
- соответствие материала, фактуры, застёжки, декора, рукавов и типа изделия исходным характеристикам.

В массовой обработке Excel добавляются столбцы:

- `Score`
- `Найденные проблемы`

## Запуск

    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    python scripts\run_server.py

Откройте: http://localhost:8000

На Windows можно запускать двойным кликом `start_server.bat`. Он создаёт
папку `logs` и пишет полный лог запуска/ошибок в файл `server_дата_время.log`.
Если в новой папке нет `.env`, батник создаст его из `.env.example` и остановится:
перенесите настройки из старого `.env` или заполните провайдера/API/пути к модели.

Для обычного запуска не используйте `--reload`: RAG/ChromaDB пишет runtime-файлы
во время генерации, и dev-reloader может оборвать запрос в браузере.

## Проверка

    python -m unittest discover tests

## Автор

Дипломная работа (ВКР)  
Автор: Шаршунова Екатерина Андреевна
Тема: "Интеллектуальный помощник для обработки и генерации текстового контента в электронной коммерции с использованием RAG"
