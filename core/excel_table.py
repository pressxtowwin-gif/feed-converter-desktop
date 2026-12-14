#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core.excel_table
Создание и обновление Excel-таблиц по нормализованным данным фида.

Главный принцип обновления:
- XML — источник истины для динамических полей;
- ручные поля сохраняются строго по ID квартиры, а не по номеру строки;
- существующие листы и оформление сохраняются при обновлении строк по ID.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
except ImportError as exc:
    raise SystemExit(
        "Не установлен openpyxl. Установите зависимость командой: python3 -m pip install openpyxl"
    ) from exc

from tempfile import NamedTemporaryFile
from .feed_parser import normalize_cell_value
from .project_fields import COLUMNS, DEAL, controlled_values

EXCEL_ENGINE_VERSION = "0.6-project-fields-by-id"

# Эти поля всегда обновляются из XML для существующих строк.
DYNAMIC_UPDATE_FIELDS = {
    "Номер квартиры",
    "Телефон",
    "Отделка",
    "Цена",
    "Цена со скидкой",
    "Описание",
    "Планировка",
}

# Эти поля при обновлении сохраняются из старой таблицы по ID, если в старой таблице есть значение.
MANUAL_OR_STATIC_FIELDS = {
    "Название ЖК",
    "Корпус",
    "Наименование застройщика",
    "Адрес",
    "Количество комнат",
    "Этаж",
    "Этажность дома",
    "Общая площадь",
    "Проектная декларация",
    "Главное изображение",
}


def normalize_id(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    return text


def is_blank(value: Any) -> bool:
    return value is None or str(value).strip() == ""


def cell_value(column, value):
    if value is None:
        return ""
    if column in ("ID квартиры", "Номер квартиры"):
        return "" if is_blank(value) else str(value)
    if column in ("Количество комнат", "Цена", "Цена со скидкой", "Этаж", "Этажность дома", "Общая площадь"):
        return normalize_cell_value(value)
    return value


def put_value(cell, value):
    if value == "" and cell.value is None:
        return
    if cell.value == value:
        return
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"
        if cell.number_format == "General":
            cell.number_format = "@"


def apartment_sheet(wb):
    return wb["Квартиры"] if "Квартиры" in wb.sheetnames else wb.active


def patch_workbook(source, output, columns, *, rows=None, fields=None):
    """Update by ID without recreating worksheets. Settings-only saves never remove rows."""
    wb = load_workbook(source)
    ws = apartment_sheet(wb)
    headers = header_map(ws)
    if "ID квартиры" not in headers:
        raise ValueError("Не найден столбец ID квартиры.")
    for name in columns:
        if name not in headers:
            index = ws.max_column + 1
            headers[name] = index
            style_header_cell(ws.cell(1, index, name))
            set_column_width(ws, index, name)
    desired = {normalize_id(r["ID квартиры"]): r for r in rows or []}
    seen = set()
    for i in range(ws.max_row, 1, -1):
        key = normalize_id(ws.cell(i, headers["ID квартиры"]).value)
        if not key:
            continue
        if key in seen:
            raise ValueError(f"Повтор ID квартиры: {key}")
        seen.add(key)
        if rows is not None and key not in desired:
            ws.delete_rows(i)
            continue
        values = fields if rows is None else desired[key]
        for name, value in values.items():
            cell = ws.cell(i, headers[name])
            if not cell.has_style:
                style_body_cell(cell)
            put_value(cell, value)
    for key, row in desired.items():
        if key in seen:
            continue
        i = ws.max_row + 1
        for name, value in row.items():
            cell = ws.cell(i, headers[name])
            style_body_cell(cell)
            put_value(cell, value)
    if rows is not None and ws.auto_filter.ref:
        ws.auto_filter.ref = ws.dimensions
    output = Path(output)
    with NamedTemporaryFile(dir=output.parent, suffix=".xlsx", delete=False) as handle:
        temp = Path(handle.name)
    try:
        wb.save(temp)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def style_header_cell(cell) -> None:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin = Side(style="thin", color="D9E2F3")
    cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)


def style_body_cell(cell) -> None:
    cell.alignment = Alignment(vertical="top", wrap_text=True)
    thin = Side(style="thin", color="D9E2F3")
    cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)


def set_column_width(ws, col_idx: int, col_name: str) -> None:
    widths = {
        "ID квартиры": 14,
        "Название ЖК": 18,
        "Корпус": 22,
        "Номер квартиры": 16,
        "Наименование застройщика": 26,
        "Телефон": 22,
        "Адрес": 34,
        "Количество комнат": 16,
        "Отделка": 22,
        "Цена": 15,
        "Цена со скидкой": 18,
        "Этаж": 10,
        "Этажность дома": 16,
        "Общая площадь": 16,
        "Описание": 45,
        "Проектная декларация": 28,
        "Главное изображение": 35,
        "Планировка": 35,
    }
    width = widths.get(col_name, 35 if col_name.startswith("Изображение ") else 18)
    ws.column_dimensions[get_column_letter(col_idx)].width = width


def apply_formatting(ws, columns: list[str]) -> None:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    for col_idx, col_name in enumerate(columns, start=1):
        style_header_cell(ws.cell(row=1, column=col_idx))
        set_column_width(ws, col_idx, col_name)

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            style_body_cell(cell)


def write_rows_to_xlsx(rows: list[dict[str, Any]], columns: list[str], output: str | Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Квартиры"

    for col_idx, col_name in enumerate(columns, start=1):
        ws.cell(row=1, column=col_idx, value=col_name)

    for row_idx, row_data in enumerate(rows, start=2):
        for col_idx, col_name in enumerate(columns, start=1):
            put_value(ws.cell(row_idx, col_idx), cell_value(col_name, row_data.get(col_name)))

    apply_formatting(ws, columns)
    wb.save(output)


def create_excel_from_feed_rows(rows: list[dict[str, Any]], feed_columns: list[str], output: str | Path, *, settings=None) -> dict[str, Any]:
    # Важно: parse_universal() уже вызвал build_columns() и разложил изображения по колонкам.
    # Повторно вызывать build_columns() нельзя, иначе изображения пропадут.
    columns = list(feed_columns)
    if settings is not None:
        fields = controlled_values(settings)
        columns = list(COLUMNS)
        rows = [dict(row, **fields) for row in rows]
    write_rows_to_xlsx(rows, columns, output)
    return {"rows": len(rows), "columns": len(columns), "output": str(output)}


def header_map(ws) -> dict[str, int]:
    headers: dict[str, int] = {}
    for cell in ws[1]:
        if cell.value is not None and str(cell.value).strip():
            name = str(cell.value).strip()
            if name == DEAL.strip():
                name = DEAL
            if name in headers:
                raise ValueError(f"Повтор столбца: {name}")
            headers[name] = cell.column
    return headers


def row_values_by_header(ws, headers: dict[str, int], row_num: int) -> dict[str, Any]:
    return {name: ws.cell(row=row_num, column=col_idx).value for name, col_idx in headers.items()}


def read_existing_rows_by_id(excel_path: str | Path) -> tuple[dict[str, dict[str, Any]], list[str], int]:
    wb = load_workbook(excel_path)
    ws = apartment_sheet(wb)
    headers = header_map(ws)

    if "ID квартиры" not in headers:
        raise ValueError('В Excel не найден обязательный столбец "ID квартиры"')

    existing: dict[str, dict[str, Any]] = {}
    filled_rows = 0
    id_col = headers["ID квартиры"]

    for row_num in range(2, ws.max_row + 1):
        apt_id = normalize_id(ws.cell(row=row_num, column=id_col).value)
        if not apt_id:
            continue
        filled_rows += 1
        existing[apt_id] = row_values_by_header(ws, headers, row_num)

    old_columns = list(headers.keys())
    return existing, old_columns, filled_rows


def make_updated_row(feed_row: dict[str, Any], old_row: dict[str, Any] | None, output_columns: list[str], *, fields=None, profile=None) -> tuple[dict[str, Any], int]:
    """Создает строку для новой таблицы и возвращает количество измененных ячеек.

    Счетчик изменений отражает только реальные перезаписи существующей строки
    значениями из XML. Ручные и пользовательские поля, сохраненные из старой
    таблицы, не считаются обновленными.
    """
    result: dict[str, Any] = {}
    changed_cells = 0

    for col in output_columns:
        feed_value = feed_row.get(col, "")
        old_value = old_row.get(col, "") if old_row else ""
        value_from_feed = False

        if fields and col in fields:
            result[col] = fields[col]
            continue
        profile_key = "Изображения" if col.startswith("Изображение ") else col
        if col == "ID квартиры":
            value = feed_row.get(col, old_value)
            value_from_feed = old_row is None
        elif old_row and (profile or {}).get(profile_key) is False:
            value = old_value
        elif col.startswith("Изображение "):
            value = feed_value
            value_from_feed = True
        elif col in DYNAMIC_UPDATE_FIELDS:
            value = feed_value
            value_from_feed = True
        elif col in MANUAL_OR_STATIC_FIELDS:
            # Для существующих строк сохраняем ручную/статичную информацию, если она есть.
            # Для новых строк берем данные из XML. Если существующее значение было очищено,
            # восстанавливаем XML-значение и считаем это обновлением ячейки.
            value_from_feed = old_row is None or is_blank(old_value)
            value = feed_value if value_from_feed else old_value
        else:
            # Пользовательские дополнительные колонки, если появятся в таблице, сохраняем по ID.
            value = old_value if old_row else feed_value
            value_from_feed = old_row is None

        normalized_value = cell_value(col, value)
        result[col] = normalized_value

        if old_row is not None and value_from_feed:
            old_norm = cell_value(col, old_value)
            if old_norm != normalized_value:
                changed_cells += 1

    return result, changed_cells


def update_excel_from_feed_rows(
    rows: list[dict[str, Any]],
    feed_columns: list[str],
    excel_path: str | Path,
    output_path: str | Path,
    *,
    settings=None,
    previous_feed_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    existing_by_id, old_columns, excel_rows_before = read_existing_rows_by_id(excel_path)

    feed_by_id: dict[str, dict[str, Any]] = {}
    feed_order: list[str] = []
    for row in rows:
        apt_id = normalize_id(row.get("ID квартиры"))
        if not apt_id:
            continue
        if apt_id not in feed_by_id:
            feed_order.append(apt_id)
        feed_by_id[apt_id] = row

    fields = controlled_values(settings) if settings is not None else {}
    output_columns = list(dict.fromkeys([*old_columns, *(COLUMNS if settings is not None else feed_columns)]))

    previous_feed_by_id: dict[str, dict[str, Any]] = {}
    for row in (previous_feed_rows if previous_feed_rows is not None else rows):
        prev_id = normalize_id(row.get("ID квартиры"))
        if prev_id:
            previous_feed_by_id[prev_id] = row

    output_rows: list[dict[str, Any]] = []
    added = 0
    processed_apartments = 0
    updated_apartments = 0
    updated_cells = 0
    prices_changed = 0
    added_ids: list[str] = []
    price_changes: list[dict[str, str]] = []
    restored_excel_rows = 0
    restored_excel_ids: list[str] = []
    repaired_excel_apartments = 0
    repaired_excel_cells = 0
    repaired_excel_apartment_ids: list[str] = []
    repaired_excel_cells_by_apartment: dict[str, int] = {}

    for apt_id in feed_order:
        processed_apartments += 1
        feed_row = feed_by_id[apt_id]
        old_row = existing_by_id.get(apt_id)
        if apt_id not in previous_feed_by_id:
            added += 1
            added_ids.append(apt_id)
        if old_row is None and apt_id in previous_feed_by_id:
            restored_excel_rows += 1
            restored_excel_ids.append(apt_id)
        new_row, changed_cells = make_updated_row(
            feed_row, old_row, output_columns, fields=fields, profile=(settings or {}).get("update_fields")
        )
        if old_row is not None and changed_cells > 0:
            updated_apartments += 1
            updated_cells += changed_cells
        # A price that was correct at the previous snapshot is a feed change, not damage.
        if old_row and apt_id in previous_feed_by_id:
            previous_price = normalize_cell_value(previous_feed_by_id[apt_id].get("Цена"))
            if (previous_price == normalize_cell_value(old_row.get("Цена"))
                    and previous_price != normalize_cell_value(new_row.get("Цена"))):
                changed_cells -= 1
        if old_row is not None and changed_cells > 0:
            repaired_excel_apartments += 1
            repaired_excel_cells += changed_cells
            repaired_excel_apartment_ids.append(apt_id)
            repaired_excel_cells_by_apartment[apt_id] = changed_cells
        if apt_id in previous_feed_by_id:
            old_price = normalize_cell_value(previous_feed_by_id[apt_id].get("Цена"))
            new_price = normalize_cell_value(feed_row.get("Цена"))
            if old_price != new_price:
                prices_changed += 1
                price_changes.append({
                    "ID квартиры": apt_id,
                    "old_price": old_price,
                    "new_price": new_price,
                })
        output_rows.append(new_row)

    deleted_ids = sorted(set(previous_feed_by_id) - set(feed_by_id))
    deleted = len(deleted_ids)

    patch_workbook(excel_path, output_path, output_columns, rows=output_rows)

    return {
        "engine_version": EXCEL_ENGINE_VERSION,
        "excel_rows_before": excel_rows_before,
        "feed_rows": len(feed_order),
        "processed_apartments": processed_apartments,
        "deleted": deleted,
        "added": added,
        "updated_apartments": updated_apartments,
        "updated_cells": updated_cells,
        "prices_changed": prices_changed,
        "restored_excel_rows": restored_excel_rows,
        "repaired_excel_apartments": repaired_excel_apartments,
        "repaired_excel_cells": repaired_excel_cells,
        "added_ids": added_ids,
        "deleted_ids": deleted_ids,
        "price_changes": price_changes,
        "restored_excel_ids": restored_excel_ids,
        "repaired_excel_apartment_ids": repaired_excel_apartment_ids,
        "repaired_excel_cells_by_apartment": repaired_excel_cells_by_apartment,
        "excel_rows_after": len(output_rows),
        "output": str(output_path),
    }
