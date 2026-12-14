from pathlib import Path

import pytest

from food_agent.sanitize import (
    AnalysisError,
    claude_read_deny_rule,
    clean_filename,
    is_inside,
    needs_formula_escape,
    parse_analysis,
)

from .conftest import food_json


def test_parse_food():
    a = parse_analysis(food_json())
    assert a.is_food and a.name == "滷肉飯" and a.weight_g == 450 and a.calories_kcal == 750
    assert a.ingredients == ("白飯", "滷肉")


def test_parse_strips_code_fence_and_extra_text():
    a = parse_analysis("好的，結果如下：\n```json\n" + food_json() + "\n```\n以上。")
    assert a.name == "滷肉飯"


def test_parse_coerces_numbers_and_ingredients_string():
    a = parse_analysis(food_json(weight_g="約 450.4 g", calories_kcal=749.6, ingredients="白飯、滷肉、白飯"))
    assert (a.weight_g, a.calories_kcal) == (450, 750)
    assert a.ingredients == ("白飯", "滷肉")


def test_parse_not_food():
    a = parse_analysis('{"is_food": false, "name": "", "short_name": "橘貓", "ingredients": ["一隻橘貓"]}')
    assert not a.is_food
    assert a.name == "不是食物"
    assert a.ingredients == ("一隻橘貓",)
    assert a.weight_g is None and a.calories_kcal == 0


def test_parse_not_food_without_ingredients_uses_short_name():
    a = parse_analysis('{"is_food": false, "short_name": "鍵盤"}')
    assert a.ingredients == ("鍵盤",)


@pytest.mark.parametrize(
    "text",
    [
        "我看不出來",
        "{not json}",
        "[1, 2]",
        '{"is_food": "yes"}',
        food_json(name=""),
        food_json(weight_g=0),
        food_json(calories_kcal=99999),
        food_json(calories_kcal="很多"),
        food_json(weight_g=True),
    ],
)
def test_parse_rejects_bad_answers(text):
    with pytest.raises(AnalysisError):
        parse_analysis(text)


def test_parse_flattens_newlines_and_truncates():
    a = parse_analysis(food_json(name="滷肉\n飯" + "很" * 100))
    assert "\n" not in a.name and len(a.name) == 30


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("滷肉飯", "滷肉飯"),
        ("..\\..\\Windows\\evil:name", "Windowsevilname"),
        ("a/b", "ab"),
        ("／etc：passwd", "etcpasswd"),
        ("CON", "未命名"),
        ("nul.txt", "未命名"),
        ("...", "未命名"),
        ("", "未命名"),
        ("牛肉 麵", "牛肉_麵"),
        ("非食物-橘貓", "非食物-橘貓"),
    ],
)
def test_clean_filename(label, expected):
    assert clean_filename(label) == expected


def test_clean_filename_limits_length():
    assert len(clean_filename("很" * 50)) == 20


def test_is_inside(tmp_path: Path):
    assert is_inside(tmp_path, tmp_path / "a.jpg")
    assert not is_inside(tmp_path / "photos", tmp_path / "photos" / ".." / "x.jpg")


@pytest.mark.parametrize("value", ["=1+1", "+1", "-1", "@SUM(A1)", "  =HYPERLINK(1)"])
def test_needs_formula_escape(value):
    assert needs_formula_escape(value)


def test_plain_text_needs_no_escape():
    assert not needs_formula_escape("滷肉飯")


def test_deny_rule_format():
    rule = claude_read_deny_rule(Path.cwd())
    assert rule.startswith("Read(//") and rule.endswith("/**)")
    assert "\\" not in rule and ":" not in rule
