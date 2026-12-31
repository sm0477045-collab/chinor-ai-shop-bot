"""Fallback handler for unknown commands/messages (always last)."""

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.types import CallbackQuery, Message

router = Router()


@router.message(StateFilter(None), F.text.startswith("/"))
async def unknown_command(message: Message) -> None:
    """Handle unknown slash commands."""
    await message.answer("Unknown command. Send /help")


@router.message(StateFilter(None))
async def unknown_message(message: Message) -> None:
    """Handle stickers and other unsupported messages outside forms."""
    await message.answer("I understand text, voice and photos. Send /help")


@router.message()
async def invalid_form_input(message: Message) -> None:
    """Handle non-expected input inside any active form."""
    await message.answer("Please answer the question above or press Cancel.")


@router.callback_query()
async def stale_callback(callback: CallbackQuery) -> None:
    """Handle outdated or unhandled inline buttons."""
    await callback.answer("This button does not work now.", show_alert=False)
