"""
Модуль массовой обработки товаров через Excel-файлы.

Позволяет менеджеру загрузить Excel-таблицу со списком товаров
и получить обратно такой же файл, но с заполненными описаниями.

Это удобно для массовой работы: вместо того чтобы генерировать
описание каждого товара по одному, можно подготовить таблицу
со всеми товарами и обработать их за один раз.

Поддерживаемые форматы: .xlsx (Microsoft Excel).

Структура входного файла (столбцы):
    A -- Название товара
    B -- Категория
    C -- Характеристики товара (обязательный столбец)
    D -- Дополнительный контекст (необязательно)

В выходном файле добавляется столбец:
    E -- Сгенерированное описание
    F -- Score валидатора
    G -- Найденные проблемы
"""

import io
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

from app.rag.engine import get_engine
from app.validation.validator import DescriptionValidator


def create_template() -> bytes:
    """
    Создаёт шаблон Excel-файла для массовой загрузки товаров.

    Шаблон содержит заголовки столбцов и пример заполнения
    в первой строке, чтобы менеджеру было понятно,
    какие данные вносить в каждый столбец.

    Возвращает:
        Содержимое .xlsx файла в виде байтов
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Товары"

    # Стили для заголовков
    header_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # Заголовки столбцов
    headers = [
        "Название товара",
        "Категория",
        "Характеристики товара",
        "Дополнительный контекст",
        "Сгенерированное описание",
        "Score",
        "Найденные проблемы",
    ]

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border

    # Пример заполнения, чтобы менеджеру было понятнее
    example_row = [
        "Платье Befree",
        "Одежда / Платье",
        "Принт: в цветок, материал: хлопок, застежка: замок ",
        "Для маркетплейса Ozon, молодёжная аудитория",
        "(заполнится автоматически)",
        "(заполнится автоматически)",
        "(заполнится автоматически)",
    ]

    example_font = Font(name="Arial", size=10, italic=True, color="888888")
    for col_idx, value in enumerate(example_row, 1):
        cell = ws.cell(row=2, column=col_idx, value=value)
        cell.font = example_font
        cell.border = thin_border

    # Ширина столбцов
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 50
    ws.column_dimensions["D"].width = 35
    ws.column_dimensions["E"].width = 60
    ws.column_dimensions["F"].width = 12
    ws.column_dimensions["G"].width = 55

    # Высота строки заголовков
    ws.row_dimensions[1].height = 30

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


async def process_excel(file_bytes: bytes, task_type: str = "description") -> bytes:
    """
    Обрабатывает загруженный Excel-файл: проходит по каждой строке,
    генерирует текст через RAG и записывает результат в новый столбец.

    Аргументы:
        file_bytes -- содержимое загруженного .xlsx файла
        task_type  -- тип задачи (description, review, question, complaint)

    Возвращает:
        Содержимое .xlsx файла с заполненными результатами

    Порядок работы:
        1. Открывает Excel-файл из памяти
        2. Читает каждую строку, начиная со второй (первая -- заголовки)
        3. Для каждой строки вызывает RAG-движок с данными из столбцов
        4. Записывает результат в столбец E
        5. Для описаний запускает валидатор и пишет score/проблемы в F/G
        6. Возвращает готовый файл
    """
    wb = load_workbook(io.BytesIO(file_bytes))
    ws = wb.active

    engine = get_engine()
    validator = DescriptionValidator() if task_type == "description" else None

    # Стили для столбца с результатами
    result_font = Font(name="Arial", size=10)
    result_align = Alignment(vertical="top", wrap_text=True)
    score_align = Alignment(horizontal="center", vertical="center")
    issue_align = Alignment(vertical="top", wrap_text=True)
    ok_fill = PatternFill(start_color="E7F7EA", end_color="E7F7EA", fill_type="solid")
    warning_fill = PatternFill(start_color="FFF4D4", end_color="FFF4D4", fill_type="solid")
    error_fill = PatternFill(start_color="FFE4E4", end_color="FFE4E4", fill_type="solid")

    # Определяем, есть ли уже столбец с результатами (столбец E)
    result_col = 5
    score_col = 6
    issues_col = 7

    # Проверяем заголовки результирующих столбцов
    result_headers = {
        result_col: "Сгенерированное описание",
        score_col: "Score",
        issues_col: "Найденные проблемы",
    }
    for col_idx, title in result_headers.items():
        header_cell = ws.cell(row=1, column=col_idx)
        if not header_cell.value or header_cell.value == "(заполнится автоматически)":
            header_cell.value = title
        header_cell.font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
        header_cell.fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
        header_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # Счётчики для отчёта
    processed = 0
    errors = 0

    # Обрабатываем каждую строку, начиная со второй
    for row_idx in range(2, ws.max_row + 1):
        product_name = str(ws.cell(row=row_idx, column=1).value or "").strip()
        category = str(ws.cell(row=row_idx, column=2).value or "").strip()
        info = str(ws.cell(row=row_idx, column=3).value or "").strip()
        context = str(ws.cell(row=row_idx, column=4).value or "").strip()

        # Пропускаем пустые строки и строку-пример
        if not info or info == "(заполнится автоматически)":
            continue

        try:
            result_text, _ = await engine.generate(
                task_type=task_type,
                input_text=info,
                product_name=product_name,
                product_category=category,
                additional_context=context,
            )

            cell = ws.cell(row=row_idx, column=result_col, value=result_text)
            cell.font = result_font
            cell.alignment = result_align

            if validator:
                validation = validator.validate(result_text, characteristics=info)
                score_cell = ws.cell(row=row_idx, column=score_col, value=round(validation.score, 2))
                score_cell.font = result_font
                score_cell.alignment = score_align

                issues_cell = ws.cell(row=row_idx, column=issues_col, value=validation.to_excel_string())
                issues_cell.font = result_font
                issues_cell.alignment = issue_align

                if validation.score < 0.5:
                    fill = error_fill
                elif validation.score < 0.8:
                    fill = warning_fill
                else:
                    fill = ok_fill

                cell.fill = fill
                score_cell.fill = fill
                issues_cell.fill = fill

            processed += 1

        except Exception as e:
            cell = ws.cell(row=row_idx, column=result_col, value=f"Ошибка: {e}")
            cell.font = Font(name="Arial", size=10, color="FF0000")
            ws.cell(row=row_idx, column=score_col, value=0).fill = error_fill
            issues_cell = ws.cell(row=row_idx, column=issues_col, value=str(e))
            issues_cell.font = Font(name="Arial", size=10, color="FF0000")
            issues_cell.alignment = issue_align
            errors += 1

    # Ширина столбца результата
    ws.column_dimensions["E"].width = 80
    ws.column_dimensions["F"].width = 12
    ws.column_dimensions["G"].width = 70

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()
