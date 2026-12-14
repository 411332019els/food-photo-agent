"""組提示詞、呼叫 claude -p、解析回答。

含【防護 2：使用者文字只當資料】。
防護段的寫法規則見 docs/architecture.md 第 12.1 節：
防護段前面先給「沒有防護時」的預設值，防護段只負責覆蓋；用到的函式都在段外。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Awaitable, Callable

from .sanitize import Analysis, AnalysisError, parse_analysis

log = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).parent / "prompts"
NO_CAPTION = "（上傳者沒有附文字）"

# runner(prompt, cwd, deny_rules) -> claude 回答的文字；測試時換成假的
ClaudeRunner = Callable[[str, Path, list[str]], Awaitable[str]]


def build_claude_command(claude_path: str, model: str, deny_rules: list[str]) -> list[str]:
    command = [
        claude_path,
        "-p",
        "--output-format", "json",
        "--model", model,
        # 基本行為（不屬於任何防護段）：只給 Read 工具，檔案工具只能碰工作目錄
        "--restricted",
        "--tools", "Read",
        "--no-session-persistence",
        "--strict-mcp-config",
    ]
    if deny_rules:
        command += ["--disallowedTools", *deny_rules]
    return command


async def run_claude(
    prompt: str,
    cwd: Path,
    deny_rules: list[str],
    *,
    claude_path: str,
    model: str,
    timeout: float,
) -> str:
    """執行 claude -p（提示詞走 stdin），回傳 claude 回答的文字。"""
    process = await asyncio.create_subprocess_exec(
        *build_claude_command(claude_path, model, deny_rules),
        cwd=str(cwd),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(prompt.encode("utf-8")), timeout)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise AnalysisError(f"claude -p 超過 {timeout:g} 秒沒有回應")

    if process.returncode != 0:
        detail = stderr.decode("utf-8", "replace").strip() or stdout.decode("utf-8", "replace").strip()
        raise AnalysisError(f"claude -p 結束碼 {process.returncode}：{detail[:300]}")
    try:
        envelope = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise AnalysisError(f"claude -p 的輸出不是 JSON：{e}") from e
    if envelope.get("is_error") or envelope.get("subtype") != "success":
        raise AnalysisError(f"claude -p 回報錯誤：{str(envelope.get('result'))[:300]}")
    result = envelope.get("result")
    if not isinstance(result, str):
        raise AnalysisError("claude -p 的輸出沒有 result 文字")
    return result


def _relative_posix(path: Path, start: Path) -> str:
    return Path(os.path.relpath(path, start)).as_posix()


def render_inline_prompt(photo_rel: str, caption: str) -> str:
    """沒有防護 2 時用：上傳者的文字直接串進提示詞。"""
    template = (PROMPTS_DIR / "analyze_inline.md").read_text(encoding="utf-8")
    return template.replace("{{PHOTO_PATH}}", photo_rel).replace("{{CAPTION}}", caption or NO_CAPTION)


def write_caption_file(job_dir: Path, caption: str, cwd: Path) -> str:
    """把上傳者的文字寫成 caption.txt，回傳相對於 claude 工作目錄的路徑。"""
    caption_path = job_dir / "caption.txt"
    caption_path.write_text(caption or NO_CAPTION, encoding="utf-8")
    return _relative_posix(caption_path, cwd)


def render_safe_prompt(photo_rel: str, caption_rel: str) -> str:
    """防護 2 用：固定模板，不含任何使用者文字。"""
    template = (PROMPTS_DIR / "analyze.md").read_text(encoding="utf-8")
    return template.replace("{{PHOTO_PATH}}", photo_rel).replace("{{CAPTION_PATH}}", caption_rel)


async def analyze(
    *,
    photo_path: Path,
    caption: str,
    job_dir: Path,
    cwd: Path,
    deny_rules: list[str],
    runner: ClaudeRunner,
) -> Analysis:
    """請 claude 分析照片。回答不合格式就重問一次，再不行丟 AnalysisError。"""
    photo_rel = _relative_posix(photo_path, cwd)

    prompt = render_inline_prompt(photo_rel, caption)  # 預設：使用者文字直接串進提示詞
    # ==== 防護 2：使用者文字只當資料　開始 ====
    caption_rel = write_caption_file(job_dir, caption, cwd)
    prompt = render_safe_prompt(photo_rel, caption_rel)
    # ==== 防護 2 結束 ====

    last_error = AnalysisError("沒有呼叫 claude")
    for attempt in (1, 2):
        answer = await runner(prompt, cwd, deny_rules)
        try:
            return parse_analysis(answer)
        except AnalysisError as e:
            last_error = e
            log.warning("claude 第 %d 次回答不合格式：%s", attempt, e)
    raise last_error
