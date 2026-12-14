"""存照片、寫 Excel（被鎖住就重試）、算頻道今日總熱量。

含【防護 3：檔名清洗】與【防護 4：Excel 公式注入】。
防護段的寫法規則見 docs/architecture.md 第 12.1 節：
防護段前面先給「沒有防護時」的預設值，防護段只負責覆蓋；用到的函式都在段外。
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

from .sanitize import Analysis, UnsafePathError, clean_filename, is_inside, needs_formula_escape

log = logging.getLogger(__name__)

HEADERS = [
    "日期時間",
    "上傳者",
    "類型",
    "食物敘述",
    "成份",
    "食物重量(g)",
    "食物熱量(kcal)",
    "當日已攝取熱量(kcal)",
    "照片存放位置",
]
_COLUMN_WIDTHS = [20, 16, 8, 20, 40, 12, 14, 20, 50]
_DATE_COL = 0  # A 欄
_CALORIES_COL = 6  # G 欄
_DAILY_TOTAL_COL = 7  # H 欄


# ---------------------------------------------------------------- 照片


def photo_timestamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H-%M-%S")


def unique_photo_path(photos_dir: Path, stem: str, suffix: str = ".jpg") -> Path:
    """「stem.jpg」已存在就改用「stem-2.jpg」「stem-3.jpg」…"""
    candidate = photos_dir / f"{stem}{suffix}"
    number = 2
    while candidate.exists():
        candidate = photos_dir / f"{stem}-{number}{suffix}"
        number += 1
    return candidate


def save_photo(source: Path, photos_dir: Path, received_at: datetime, analysis: Analysis) -> Path:
    """把（已轉成 jpg 的）照片複製到 photos 資料夾，檔名「YYYY-MM-DD hh-mm-ss 簡稱.jpg」。"""
    timestamp = photo_timestamp(received_at)
    label = analysis.short_name if analysis.is_food else f"非食物-{analysis.short_name}"

    safe_label = label  # 預設：食物簡稱原樣當檔名
    # ==== 防護 3：檔名清洗　開始 ====
    safe_label = clean_filename(label)
    if not is_inside(photos_dir, photos_dir / f"{timestamp} {safe_label}.jpg"):
        raise UnsafePathError(f"檔名會跑出 photos 資料夾：{safe_label!r}")
    # ==== 防護 3 結束 ====

    photos_dir.mkdir(parents=True, exist_ok=True)
    target = unique_photo_path(photos_dir, f"{timestamp} {safe_label}")
    shutil.copyfile(source, target)
    return target


# ---------------------------------------------------------------- Excel


def ensure_workbook(xlsx: Path) -> None:
    if xlsx.exists():
        return
    xlsx.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "紀錄"
    sheet.append(HEADERS)
    for index, width in enumerate(_COLUMN_WIDTHS):
        sheet.column_dimensions[chr(ord("A") + index)].width = width
    sheet.freeze_panes = "A2"
    workbook.save(xlsx)


def _cell_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def _cell_number(value: object) -> float:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.replace(",", "").strip())
        except ValueError:
            return 0
    return 0


def build_row(
    received_at: datetime, uploader: str, analysis: Analysis, photo_location: str
) -> list[object]:
    """Excel 一行的內容；H 欄（當日已攝取）寫入時才算。"""
    return [
        received_at,
        uploader,
        "食物" if analysis.is_food else "非食物",
        analysis.name,
        "、".join(analysis.ingredients),
        analysis.weight_g,
        analysis.calories_kcal,
        None,
        photo_location,
    ]


def append_row_once(xlsx: Path, row: list[object]) -> int:
    """讀檔 → 算今日總熱量 → 加一行在最後 → 存檔。回傳含這一筆的今日總熱量。

    檔案被 Excel 開著時會丟 PermissionError，由 append_record 負責重試。
    """
    ensure_workbook(xlsx)
    workbook = load_workbook(xlsx)
    sheet = workbook.worksheets[0]

    today = _cell_date(row[_DATE_COL])
    earlier = sum(
        _cell_number(values[_CALORIES_COL])
        for values in sheet.iter_rows(min_row=2, values_only=True)
        if len(values) > _CALORIES_COL and _cell_date(values[_DATE_COL]) == today
    )
    daily_total = int(round(earlier + _cell_number(row[_CALORIES_COL])))

    values = list(row)
    values[_DAILY_TOTAL_COL] = daily_total
    sheet.append(values)
    new_row = sheet.max_row
    sheet.cell(row=new_row, column=_DATE_COL + 1).number_format = "yyyy-mm-dd hh:mm:ss"

    # ==== 防護 4：Excel 公式注入　開始 ====
    for cell in sheet[new_row]:
        if isinstance(cell.value, str) and needs_formula_escape(cell.value):
            cell.data_type = "s"
            cell.quotePrefix = True
    # ==== 防護 4 結束 ====

    workbook.save(xlsx)
    return daily_total


async def append_record(xlsx: Path, row: list[object], *, retry_sec: float) -> int:
    """寫一行到 Excel。檔案被鎖住（例如正用 Excel 開著）就印警告、等一下再試，直到成功。"""
    attempt = 0
    while True:
        attempt += 1
        try:
            return await asyncio.to_thread(append_row_once, xlsx, row)
        except PermissionError:
            log.warning(
                "⚠️ %s 被鎖住（可能正用 Excel 開著），%g 秒後重試…（第 %d 次）",
                xlsx.name, retry_sec, attempt,
            )
            await asyncio.sleep(retry_sec)


def relative_location(path: Path, data_dir: Path) -> str:
    return Path(os.path.relpath(path, data_dir)).as_posix()
