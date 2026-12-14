"""清洗 claude 的輸出、檔名、Excel 文字。

防護用的函式都放在這個檔案，而且「永遠存在」：
防護段本身在 worker.py（防護 1）、analyzer.py（防護 2）、storage.py（防護 3、4），
防護段被註解掉時，這裡的函式只是沒被呼叫，不會造成 NameError。
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

MAX_NAME_LEN = 30
MAX_INGREDIENTS_LEN = 200
MAX_FILENAME_LABEL_LEN = 20
WEIGHT_RANGE_G = (1, 5000)
CALORIES_RANGE_KCAL = (0, 5000)
UNKNOWN_THING = "無法辨識的東西"


class AnalysisError(Exception):
    """claude 的輸出不能用（不是 JSON、欄位不對、數值不合理、claude 出錯）。"""


class UnsafePathError(Exception):
    """照片的存檔路徑跑到 photos 資料夾外面。"""


@dataclass(frozen=True)
class Analysis:
    is_food: bool
    name: str  # 非食物時固定是「不是食物」
    short_name: str  # 給檔名用的簡稱（尚未清洗）
    ingredients: tuple[str, ...]  # 非食物時是「判定出來照片裡是什麼」
    weight_g: int | None  # 非食物時是 None
    calories_kcal: int  # 非食物時是 0


# ---------------------------------------------------------------- claude 輸出


def extract_json_object(text: str) -> dict:
    """從 claude 的回答取出 JSON 物件：去掉 ```json 程式碼框、前後多餘文字。"""
    body = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", body, re.DOTALL)
    if fence:
        body = fence.group(1).strip()
    start, end = body.find("{"), body.rfind("}")
    if start == -1 or end <= start:
        raise AnalysisError("回答裡找不到 JSON 物件")
    try:
        obj = json.loads(body[start : end + 1])
    except json.JSONDecodeError as e:
        raise AnalysisError(f"JSON 解析失敗：{e}") from e
    if not isinstance(obj, dict):
        raise AnalysisError("JSON 不是物件")
    return obj


def one_line(value: object, limit: int) -> str:
    """轉成單行字串：去掉換行與控制字元、壓縮空白、截斷長度。"""
    if value is None:
        return ""
    text = "".join(ch for ch in str(value) if unicodedata.category(ch) != "Cc" or ch in "\t\n\r")
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _to_int(value: object, field: str, bounds: tuple[int, int]) -> int:
    if isinstance(value, bool):
        raise AnalysisError(f"{field} 不是數字")
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
        if not match:
            raise AnalysisError(f"{field} 不是數字")
        number = float(match.group())
    else:
        raise AnalysisError(f"{field} 不是數字")
    rounded = round(number)
    low, high = bounds
    if not low <= rounded <= high:
        raise AnalysisError(f"{field}={rounded} 超出合理範圍 {low}–{high}")
    return int(rounded)


def _ingredients(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        items: list[object] = re.split(r"[、,，]", value)
    elif isinstance(value, list):
        items = value
    else:
        items = []
    result: list[str] = []
    total = 0
    for item in items:
        text = one_line(item, MAX_NAME_LEN)
        if not text or text in result:
            continue
        if total + len(text) > MAX_INGREDIENTS_LEN:
            break
        result.append(text)
        total += len(text)
    return tuple(result)


def parse_analysis(text: str) -> Analysis:
    """解析並驗證 claude 的回答，不合格就丟 AnalysisError。"""
    obj = extract_json_object(text)

    is_food = obj.get("is_food")
    if not isinstance(is_food, bool):
        raise AnalysisError("is_food 必須是 true 或 false")

    short_name = one_line(obj.get("short_name"), MAX_NAME_LEN)
    ingredients = _ingredients(obj.get("ingredients"))

    if is_food:
        name = one_line(obj.get("name"), MAX_NAME_LEN)
        if not name:
            raise AnalysisError("食物的 name 不能是空的")
        return Analysis(
            is_food=True,
            name=name,
            short_name=short_name or name,
            ingredients=ingredients,
            weight_g=_to_int(obj.get("weight_g"), "weight_g", WEIGHT_RANGE_G),
            calories_kcal=_to_int(obj.get("calories_kcal"), "calories_kcal", CALORIES_RANGE_KCAL),
        )

    if not ingredients:
        ingredients = (short_name or UNKNOWN_THING,)
    return Analysis(
        is_food=False,
        name="不是食物",
        short_name=short_name or ingredients[0][:MAX_NAME_LEN],
        ingredients=ingredients,
        weight_g=None,
        calories_kcal=0,
    )


# ---------------------------------------------------------------- 防護 1 用


def claude_read_deny_rule(directory: Path) -> str:
    """產生 claude 的「禁止讀取這個資料夾」規則。

    Windows 路徑要寫成 //c/Users/... 的形式（磁碟代號小寫、斜線），
    實測 //C:/Users/... 這種寫法不會生效。
    """
    resolved = directory.resolve()
    posix = resolved.as_posix()
    if resolved.drive:
        posix = "/" + resolved.drive[0].lower() + posix[len(resolved.drive) :]
    return f"Read(/{posix.rstrip('/')}/**)"


# ---------------------------------------------------------------- 防護 3 用

_FORBIDDEN_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
FALLBACK_LABEL = "未命名"


def clean_filename(label: str) -> str:
    """把食物簡稱清成安全的檔名片段：去掉 / \\ .. : 等字元、Windows 保留名稱。"""
    text = unicodedata.normalize("NFKC", label)  # 全形的 ／＼：先轉成半形再清掉
    text = _FORBIDDEN_FILENAME_CHARS.sub("", text)
    while ".." in text:
        text = text.replace("..", "")
    text = re.sub(r"\s+", "_", text).strip(". _")
    text = text[:MAX_FILENAME_LABEL_LEN].rstrip(". _")
    if not text or text.split(".")[0].upper() in _WINDOWS_RESERVED:
        return FALLBACK_LABEL
    return text


def is_inside(base: Path, path: Path) -> bool:
    """path 解析後是否仍在 base 資料夾底下。"""
    return path.resolve().is_relative_to(base.resolve())


# ---------------------------------------------------------------- 防護 4 用


def needs_formula_escape(value: str) -> bool:
    """以 = + - @ 開頭（含前面有空白）的文字，Excel 可能當成公式。"""
    return value.lstrip()[:1] in ("=", "+", "-", "@")
