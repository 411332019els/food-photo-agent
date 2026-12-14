from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image

from food_agent.config import Config


def make_image_bytes(fmt: str = "PNG", mode: str = "RGBA") -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, (64, 48), (200, 80, 40, 255) if mode == "RGBA" else (200, 80, 40)).save(buffer, fmt)
    return buffer.getvalue()


def food_json(**overrides) -> str:
    data = {
        "is_food": True,
        "name": "滷肉飯",
        "short_name": "滷肉飯",
        "ingredients": ["白飯", "滷肉"],
        "weight_g": 450,
        "calories_kcal": 750,
    }
    data.update(overrides)
    return json.dumps(data, ensure_ascii=False)


class FakeRunner:
    """代替 claude -p：依序回傳準備好的答案，並記下每次呼叫的提示詞、工作目錄、禁止規則。"""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, Path, list[str]]] = []

    async def __call__(self, prompt: str, cwd: Path, deny_rules: list[str]) -> str:
        self.calls.append((prompt, cwd, list(deny_rules)))
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    return Config(
        discord_token="x",
        channel_id=1,
        claude_model="haiku",
        data_dir=tmp_path / "data",
        excel_retry_sec=0.01,
    )
