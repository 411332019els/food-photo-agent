"""組回覆文字，用「回覆那則訊息」的方式送出。"""

from __future__ import annotations

import discord

from .sanitize import Analysis

FAILURE_TEXT = "分析失敗，請再傳一次"


def _daily_line(daily_total: int) -> str:
    return f"📊 頻道今日已攝取：{daily_total:,} kcal"


def format_result(mention: str, analysis: Analysis, daily_total: int) -> str:
    if not analysis.is_food:
        what = "、".join(analysis.ingredients)
        return f"{mention} 你傳的不是食物，是{what}\n{_daily_line(daily_total)}"
    lines = [f"{mention} 🍱 {analysis.name}"]
    if analysis.ingredients:
        lines.append(f"成份：{'、'.join(analysis.ingredients)}")
    if analysis.weight_g is not None:
        lines.append(f"估計重量：約 {analysis.weight_g:,} g")
    lines.append(f"估計熱量：約 {analysis.calories_kcal:,} kcal")
    lines.append(_daily_line(daily_total))
    return "\n".join(lines)


def format_failure(mention: str) -> str:
    return f"{mention} {FAILURE_TEXT}"


async def send_reply(message: discord.Message, text: str) -> None:
    """回覆那則訊息。只允許 tag 上傳者本人，內容裡的 @everyone / @here / 身分組都不會生效。

    原訊息在處理期間被刪掉時，fail_if_not_exists=False 會讓它改成一般訊息送出。
    """
    allowed = discord.AllowedMentions(everyone=False, roles=False, users=[message.author], replied_user=True)
    await message.channel.send(
        text,
        reference=message.to_reference(fail_if_not_exists=False),
        allowed_mentions=allowed,
    )
