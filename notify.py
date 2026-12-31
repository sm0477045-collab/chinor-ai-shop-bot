"""Helper functions to send notifications to users and admins."""

import logging

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

from config import ADMIN_IDS

logger = logging.getLogger(__name__)


async def send_safe(
    bot: Bot,
    chat_id: int,
    text: str,
    reply_markup: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
) -> bool:
    """Send a plain text message without breaking flow if user blocked the bot."""
    try:
        await bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)
        return True
    except Exception:
        logger.warning("Failed to send message to chat_id=%s", chat_id)
        return False


async def notify_admins(
    bot: Bot,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Broadcast a notification to all configured admins."""
    for admin_id in ADMIN_IDS:
        await send_safe(bot, admin_id, text, reply_markup=reply_markup)
