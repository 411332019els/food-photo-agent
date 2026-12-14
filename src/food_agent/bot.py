"""Discord 監聽：只收 CHANNEL_ID 頻道的圖片，加 ⏳，每張照片排進 queue。"""

from __future__ import annotations

import asyncio
import logging
from pathlib import PurePath

import discord

from .config import Config
from .worker import HOURGLASS, Job, MessageGroup, Worker

log = logging.getLogger(__name__)

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".heif"}

REQUIRED_PERMISSIONS = {
    "view_channel": "View Channels",
    "send_messages": "Send Messages",
    "read_message_history": "Read Message History",
    "add_reactions": "Add Reactions",
}


def is_image(attachment: discord.Attachment) -> bool:
    if attachment.content_type:
        return attachment.content_type.startswith("image/")
    return PurePath(attachment.filename).suffix.lower() in IMAGE_SUFFIXES


class FoodBot(discord.Client):
    def __init__(self, cfg: Config, worker: Worker) -> None:
        intents = discord.Intents.default()
        intents.message_content = True  # 沒有這個拿不到文字和附件（docs/discord-bot-setup.md 第二節）
        super().__init__(intents=intents)
        self.cfg = cfg
        self.worker = worker
        self.worker_task: asyncio.Task[None] | None = None

    async def setup_hook(self) -> None:
        self.worker_task = asyncio.create_task(self.worker.run())

    async def on_ready(self) -> None:
        self.worker.bot_user = self.user
        channel = self.get_channel(self.cfg.channel_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(self.cfg.channel_id)
            except discord.HTTPException:
                channel = None
        if not isinstance(channel, discord.TextChannel):
            log.error(
                "找不到 CHANNEL_ID 指定的文字頻道。請確認 .env 的 CHANNEL_ID，"
                "以及 bot 已經被邀進那個 Server（docs/discord-bot-setup.md 第六節）。"
            )
            await self.close()
            return

        permissions = channel.permissions_for(channel.guild.me)
        missing = [label for name, label in REQUIRED_PERMISSIONS.items() if not getattr(permissions, name)]
        if missing:
            log.warning("bot 在 #%s 缺少權限：%s", channel.name, "、".join(missing))
        log.info("✅ %s 已上線，只監聽 #%s（%s）。按 Ctrl+C 結束。", self.user, channel.name, channel.guild.name)

    async def on_message(self, message: discord.Message) -> None:
        # 只聽一個頻道：其他頻道的訊息在這裡就丟掉，不下載、不記錄、不送給 claude
        if message.channel.id != self.cfg.channel_id:
            return
        if message.author.bot:
            return
        images = [a for a in message.attachments if is_image(a)]
        if not images:
            return

        try:
            await message.add_reaction(HOURGLASS)
        except discord.HTTPException:
            log.warning("加 ⏳ 失敗（bot 可能缺少 Add Reactions 權限）")

        received_at = message.created_at.astimezone().replace(tzinfo=None)  # 本機時間
        group = MessageGroup(message=message, remaining=len(images))
        for attachment in images:
            await self.worker.queue.put(
                Job(
                    group=group,
                    attachment=attachment,
                    uploader=message.author.display_name,
                    caption=message.content,
                    received_at=received_at,
                )
            )
        log.info("📥 收到 %s 的 %d 張照片，排隊中（前面還有 %d 張）",
                 message.author.display_name, len(images), self.worker.queue.qsize() - len(images))

    async def close(self) -> None:
        current = self.worker.current
        if current is not None and not current.done():
            log.info("等目前這張照片處理完再關閉…")
            try:
                await asyncio.wait_for(asyncio.shield(current), timeout=self.cfg.claude_timeout_sec * 2 + 60)
            except Exception:
                log.warning("等不到目前這張處理完，直接關閉")
        if self.worker_task is not None:
            self.worker_task.cancel()
        await super().close()
