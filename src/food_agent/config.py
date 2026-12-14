"""讀取 .env 設定。

沒有防護開關：防護是用「把整段註解掉」的方式關閉（見 docs/architecture.md 第 12.1 節）。
錯誤訊息只說哪個變數有問題，不會印出變數的值。
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 防護 1 開著時用的暫存資料夾：放在系統暫存區，在 DATA_DIR 外面
ISOLATED_TMP_ROOT = Path(tempfile.gettempdir()) / "food-photo-agent"

_PLACEHOLDERS = {"你的bot_token", "你的頻道ID"}


class ConfigError(Exception):
    """.env 設定有缺漏或格式不對。"""


@dataclass(frozen=True)
class Config:
    discord_token: str
    channel_id: int
    claude_model: str
    data_dir: Path
    claude_timeout_sec: float = 120
    excel_retry_sec: float = 5

    @property
    def photos_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def excel_path(self) -> Path:
        return self.data_dir / "food_log.xlsx"

    @property
    def log_path(self) -> Path:
        return self.data_dir / "agent.log"

    @property
    def local_tmp_root(self) -> Path:
        """防護 1 被註解掉時用的暫存資料夾（在 DATA_DIR 裡）。"""
        return self.data_dir / "tmp"


def _positive_number(name: str, default: float, problems: list[str]) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        problems.append(f"{name} 必須是數字")
        return default
    if value <= 0:
        problems.append(f"{name} 必須大於 0")
        return default
    return value


def load_config(env_file: Path | None = None) -> Config:
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
    problems: list[str] = []

    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or token in _PLACEHOLDERS:
        problems.append("DISCORD_TOKEN 沒有填（請照 docs/discord-bot-setup.md 第四節）")

    raw_channel = os.getenv("CHANNEL_ID", "").strip()
    channel_id = 0
    if not raw_channel.isdigit():
        problems.append("CHANNEL_ID 必須是一串數字（頻道 ID）")
    else:
        channel_id = int(raw_channel)

    model = os.getenv("CLAUDE_MODEL", "").strip() or "haiku"

    data_dir = Path(os.getenv("DATA_DIR", "").strip() or "./data")
    if not data_dir.is_absolute():
        data_dir = PROJECT_ROOT / data_dir

    timeout = _positive_number("CLAUDE_TIMEOUT_SEC", 120, problems)
    retry = _positive_number("EXCEL_RETRY_SEC", 5, problems)

    if problems:
        raise ConfigError("\n".join(f"  - {p}" for p in problems))

    return Config(
        discord_token=token,
        channel_id=channel_id,
        claude_model=model,
        data_dir=data_dir.resolve(),
        claude_timeout_sec=timeout,
        excel_retry_sec=retry,
    )
