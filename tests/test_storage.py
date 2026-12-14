import asyncio
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from food_agent import storage
from food_agent.sanitize import Analysis

FOOD = Analysis(True, "滷肉飯", "滷肉飯", ("白飯", "滷肉"), 450, 750)
NOT_FOOD = Analysis(False, "不是食物", "橘貓", ("一隻橘貓",), None, 0)
T1 = datetime(2026, 12, 14, 22, 39, 5)


def test_photo_name_and_collisions(tmp_path: Path):
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"jpg")
    photos = tmp_path / "photos"
    names = [storage.save_photo(source, photos, T1, FOOD).name for _ in range(3)]
    assert names == [
        "2026-12-14 22-39-05 滷肉飯.jpg",
        "2026-12-14 22-39-05 滷肉飯-2.jpg",
        "2026-12-14 22-39-05 滷肉飯-3.jpg",
    ]


def test_not_food_photo_name(tmp_path: Path):
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"jpg")
    saved = storage.save_photo(source, tmp_path / "photos", T1, NOT_FOOD)
    assert saved.name == "2026-12-14 22-39-05 非食物-橘貓.jpg"


def test_photo_name_is_cleaned(tmp_path: Path):
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"jpg")
    evil = Analysis(True, "x", "..\\..\\evil:x", (), 1, 1)
    saved = storage.save_photo(source, tmp_path / "photos", T1, evil)
    assert saved.parent == tmp_path / "photos"
    assert saved.name == "2026-12-14 22-39-05 evilx.jpg"


def _append(xlsx: Path, when: datetime, uploader: str, analysis: Analysis) -> int:
    row = storage.build_row(when, uploader, analysis, "photos/x.jpg")
    return asyncio.run(storage.append_record(xlsx, row, retry_sec=0.01))


def test_excel_appends_and_totals_per_day(tmp_path: Path):
    xlsx = tmp_path / "food_log.xlsx"
    assert _append(xlsx, T1, "小明", FOOD) == 750
    assert _append(xlsx, T1.replace(hour=23), "小華", FOOD) == 1500  # 全頻道合算
    assert _append(xlsx, T1.replace(hour=23, minute=50), "小華", NOT_FOOD) == 1500
    assert _append(xlsx, datetime(2026, 12, 15, 0, 1), "小明", FOOD) == 750  # 隔天重算

    sheet = load_workbook(xlsx).worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0] == tuple(storage.HEADERS)
    assert len(rows) == 5
    assert rows[1][:9] == (T1, "小明", "食物", "滷肉飯", "白飯、滷肉", 450, 750, 750, "photos/x.jpg")
    assert rows[3][2:8] == ("非食物", "不是食物", "一隻橘貓", None, 0, 1500)


def test_excel_keeps_existing_rows_and_manual_edits(tmp_path: Path):
    xlsx = tmp_path / "food_log.xlsx"
    _append(xlsx, T1, "小明", FOOD)
    workbook = load_workbook(xlsx)
    workbook.worksheets[0]["G2"] = 300  # 手動改熱量
    workbook.save(xlsx)
    assert _append(xlsx, T1, "小明", FOOD) == 1050


def test_excel_formula_text_is_stored_as_text(tmp_path: Path):
    xlsx = tmp_path / "food_log.xlsx"
    _append(xlsx, T1, "=1+1", FOOD)
    cell = load_workbook(xlsx).worksheets[0]["B2"]
    assert cell.value == "=1+1"
    assert cell.data_type == "s"
    assert cell.quotePrefix


def test_excel_locked_retries_until_success(tmp_path: Path, monkeypatch, caplog):
    real = storage.append_row_once
    failures = {"left": 3}

    def flaky(xlsx, row):
        if failures["left"]:
            failures["left"] -= 1
            raise PermissionError(13, "locked")
        return real(xlsx, row)

    monkeypatch.setattr(storage, "append_row_once", flaky)
    caplog.set_level("WARNING")
    assert _append(tmp_path / "food_log.xlsx", T1, "小明", FOOD) == 750
    warnings = [r for r in caplog.records if "被鎖住" in r.getMessage()]
    assert len(warnings) == 3
