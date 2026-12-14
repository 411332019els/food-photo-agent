"""進入點：讀設定 → 啟動檢查 → 啟動 Discord bot 與 worker。

用法（在專案資料夾）：uv run food-agent
"""

from __future__ import annotations

import functools
import logging
import shutil
import sys

import discord

from .analyzer import run_claude
from .bot import FoodBot
from .config import Config, ConfigError, load_config
from .storage import ensure_workbook
from .worker import Worker, clear_tmp_roots

log = logging.getLogger("food_agent")


def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _setup_logging(cfg: Config) -> None:
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logfile = logging.FileHandler(cfg.log_path, encoding="utf-8")
    logfile.setFormatter(formatter)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(console)
    root.addHandler(logfile)
    logging.getLogger("discord").setLevel(logging.WARNING)


def _fail(message: str) -> int:
    print(f"❌ {message}", file=sys.stderr)
    return 1


def run() -> int:
    _setup_console()

    try:
        cfg = load_config()
    except ConfigError as e:
        return _fail(f".env 設定有問題：\n{e}")

    claude_path = shutil.which("claude")
    if claude_path is None:
        return _fail("找不到 claude 指令。請確認 Claude Code 已安裝、而且在 PATH 上。")

    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    cfg.photos_dir.mkdir(parents=True, exist_ok=True)
    clear_tmp_roots(cfg)
    _setup_logging(cfg)
    try:
        ensure_workbook(cfg.excel_path)
    except PermissionError:
        return _fail(f"無法建立 {cfg.excel_path}，請確認沒有被其他程式鎖住。")

    runner = functools.partial(
        run_claude, claude_path=claude_path, model=cfg.claude_model, timeout=cfg.claude_timeout_sec
    )
    bot = FoodBot(cfg, Worker(cfg, runner))
    log.info("啟動中…（模型：%s，資料夾：%s）", cfg.claude_model, cfg.data_dir)
    try:
        bot.run(cfg.discord_token, log_handler=None)
    except discord.LoginFailure:
        return _fail("DISCORD_TOKEN 無效。請到 Developer Portal 重新 Reset Token 並更新 .env。")
    except discord.PrivilegedIntentsRequired:
        return _fail("Message Content Intent 沒有打開（docs/discord-bot-setup.md 第二節）。")
    return 0


def main() -> None:
    sys.exit(run())
