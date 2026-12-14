"""從 queue 一次取一張照片處理：建暫存資料夾 → claude 分析 → 存照片 → 寫 Excel → 回覆。

含【防護 1：claude 工作目錄隔離】。
防護段的寫法規則見 docs/architecture.md 第 12.1 節：
防護段前面先給「沒有防護時」的預設值，防護段只負責覆蓋；用到的函式都在段外。
"""

from __future__ import annotations

import asyncio
import io
import logging
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import discord
from PIL import Image, ImageOps

from . import reply, storage
from .analyzer import ClaudeRunner, analyze
from .config import ISOLATED_TMP_ROOT, Config
from .sanitize import Analysis, claude_read_deny_rule

log = logging.getLogger(__name__)

HOURGLASS = "⏳"


@dataclass
class MessageGroup:
    """同一則訊息的所有照片；全部處理完才拿掉 ⏳。"""

    message: discord.Message
    remaining: int


@dataclass
class Job:
    group: MessageGroup
    attachment: discord.Attachment
    uploader: str
    caption: str
    received_at: datetime


@dataclass(frozen=True)
class Outcome:
    analysis: Analysis
    daily_total: int
    photo_path: Path


def prepare_image(data: bytes, destination: Path) -> None:
    """解開圖片、依 EXIF 轉正、統一存成 jpg（順便去掉 EXIF 裡的 GPS 等資訊）。"""
    with Image.open(io.BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            background = Image.new("RGB", image.size, "white")
            background.paste(image, mask=image.getchannel("A"))
            image = background
        elif image.mode != "RGB":
            image = image.convert("RGB")
        image.save(destination, "JPEG", quality=90)


def clear_tmp_roots(cfg: Config) -> None:
    """清掉上次殘留的暫存資料夾（兩個位置都清，不管防護 1 有沒有開）。"""
    for root in (ISOLATED_TMP_ROOT, cfg.local_tmp_root):
        shutil.rmtree(root, ignore_errors=True)


async def process_photo(
    image_bytes: bytes,
    *,
    caption: str,
    uploader: str,
    received_at: datetime,
    cfg: Config,
    runner: ClaudeRunner,
) -> Outcome:
    """處理一張照片（不碰 Discord）。任何一步失敗都丟例外，不會留下照片或 Excel 紀錄。"""
    job_id = uuid.uuid4().hex

    work_root = cfg.local_tmp_root  # 預設：暫存資料夾在 DATA_DIR 裡
    claude_cwd = cfg.data_dir  # 預設：claude 在 DATA_DIR 執行
    deny_rules: list[str] = []  # 預設：沒有額外的讀取禁止
    # ==== 防護 1：claude 工作目錄隔離　開始 ====
    work_root = ISOLATED_TMP_ROOT
    claude_cwd = ISOLATED_TMP_ROOT / job_id
    deny_rules = [claude_read_deny_rule(cfg.data_dir)]
    # ==== 防護 1 結束 ====

    job_dir = work_root / job_id
    try:
        job_dir.mkdir(parents=True, exist_ok=True)
        photo_path = job_dir / "photo.jpg"
        await asyncio.to_thread(prepare_image, image_bytes, photo_path)

        analysis = await analyze(
            photo_path=photo_path,
            caption=caption,
            job_dir=job_dir,
            cwd=claude_cwd,
            deny_rules=deny_rules,
            runner=runner,
        )

        saved = await asyncio.to_thread(storage.save_photo, photo_path, cfg.photos_dir, received_at, analysis)
        row = storage.build_row(received_at, uploader, analysis, storage.relative_location(saved, cfg.data_dir))
        try:
            daily_total = await storage.append_record(cfg.excel_path, row, retry_sec=cfg.excel_retry_sec)
        except BaseException:
            saved.unlink(missing_ok=True)  # Excel 沒寫成功就不留照片
            raise
        return Outcome(analysis=analysis, daily_total=daily_total, photo_path=saved)
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


class Worker:
    """只有一個 worker，一次處理一張，Excel 不會同時被兩邊寫、累計也不會亂。"""

    def __init__(self, cfg: Config, runner: ClaudeRunner) -> None:
        self.cfg = cfg
        self.runner = runner
        self.queue: asyncio.Queue[Job] = asyncio.Queue()
        self.current: asyncio.Task[None] | None = None
        self.bot_user: discord.abc.Snowflake | None = None

    async def run(self) -> None:
        while True:
            job = await self.queue.get()
            self.current = asyncio.create_task(self._handle(job))
            # 用 wait 而不是直接 await：worker 被取消時，正在處理的那張不會跟著被取消
            await asyncio.wait([self.current])
            self.queue.task_done()

    async def _handle(self, job: Job) -> None:
        message = job.group.message
        mention = message.author.mention
        try:
            try:
                image_bytes = await job.attachment.read()
                outcome = await process_photo(
                    image_bytes,
                    caption=job.caption,
                    uploader=job.uploader,
                    received_at=job.received_at,
                    cfg=self.cfg,
                    runner=self.runner,
                )
                text = reply.format_result(mention, outcome.analysis, outcome.daily_total)
                log.info(
                    "✅ %s：%s %s kcal（今日 %s kcal）→ %s",
                    job.uploader, outcome.analysis.name, outcome.analysis.calories_kcal,
                    outcome.daily_total, outcome.photo_path.name,
                )
            except Exception:
                # 單一照片的任何錯誤，都只回「分析失敗，請再傳一次」，worker 繼續處理下一張
                log.exception("❌ 處理 %s 的照片 %s 失敗", job.uploader, job.attachment.filename)
                text = reply.format_failure(mention)
            await reply.send_reply(message, text)
        except Exception:
            log.exception("回覆 %s 失敗", job.uploader)
        finally:
            job.group.remaining -= 1
            if job.group.remaining == 0:
                await self._remove_hourglass(message)

    async def _remove_hourglass(self, message: discord.Message) -> None:
        if self.bot_user is None:
            return
        try:
            await message.remove_reaction(HOURGLASS, self.bot_user)
        except discord.HTTPException:
            log.warning("拿掉 ⏳ 失敗（訊息可能被刪了）")
