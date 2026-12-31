"""AI seller text and voice handlers (second to last router)."""

import io

import asyncpg
from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.types import CallbackQuery, Message
from aiogram.utils.chat_action import ChatActionSender

from ai.customer import answer_customer, transcribe_voice
from ai.limits import run_ai
from checks import known_products
from config import MAX_QUESTION_LENGTH, MAX_VOICE_SECONDS
from database.chat_repo import (
    add_message,
    add_missed,
    clear_messages,
    get_last_messages,
    get_open_ticket,
)
from database.orders_repo import get_user_orders
from database.products_repo import get_all_products
from database.users_repo import save_user
from handlers.support import forward_customer_message, forward_customer_voice
from keyboards import QUICK_QUESTIONS, ai_seller_menu_kb, seller_reply_kb

router = Router()

QUICK_QUESTION_MAP = dict(QUICK_QUESTIONS)


async def handle_seller_question(
    message: Message,
    bot: Bot,
    pool: asyncpg.Pool,
    user_id: int,
    user_name: str,
    text: str,
) -> None:
    """Shared pipeline for customer questions to the AI seller."""
    clean_text = text.strip()
    if len(clean_text) > MAX_QUESTION_LENGTH:
        await message.answer("Please write a shorter question.")
        return

    async with pool.acquire() as conn:
        await save_user(conn, user_id, user_name)
        await add_message(conn, user_id, "customer", clean_text)
        messages = await get_last_messages(conn, user_id, limit=12)
        products = await get_all_products(conn)
        orders = await get_user_orders(conn, user_id, limit=5)

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            user_id,
            "seller",
            answer_customer,
            messages,
            products,
            orders,
        )

    if error or result is None:
        await message.answer(error or "The AI is busy now. Try again in a minute or use the Catalog.")
        return

    answer_text = str(result.get("answer") or "").strip()
    if not answer_text:
        await message.answer("The AI is busy now. Try again in a minute or use the Catalog.")
        return

    matched_products = known_products(result.get("product_ids"), products)
    need_manager = bool(result.get("need_manager", False))
    missing = result.get("missing")

    async with pool.acquire() as conn:
        await add_message(conn, user_id, "seller", answer_text)
        if isinstance(missing, str) and missing.strip():
            await add_missed(conn, user_id, missing.strip())

    kb = seller_reply_kb(matched_products, need_manager)
    reply_markup = kb if kb.inline_keyboard else None
    await message.answer(answer_text, reply_markup=reply_markup)


@router.message(F.text == "AI seller")
async def open_ai_seller(message: Message) -> None:
    """Show ready-to-use starter questions and New chat button."""
    await message.answer(
        "Ask me anything about Chinor shop, or pick a question below:",
        reply_markup=ai_seller_menu_kb(),
    )


@router.message(Command("new"))
async def cmd_new_chat(message: Message, pool: asyncpg.Pool) -> None:
    """Clear conversation history."""
    if message.from_user is None:
        return
    async with pool.acquire() as conn:
        await clear_messages(conn, message.from_user.id)
    await message.answer("Started a new chat. How can I help you?")


@router.callback_query(F.data == "seller_new")
async def cb_new_chat(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Clear conversation history from inline button."""
    async with pool.acquire() as conn:
        await clear_messages(conn, callback.from_user.id)
    await callback.answer("Chat cleared.")
    if callback.message is not None:
        await callback.message.answer("Started a new chat. How can I help you?")


@router.callback_query(F.data.startswith("seller_q:"))
async def cb_quick_question(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Send one of the preset questions straight to the AI seller."""
    key = callback.data.split(":", 1)[1]
    question = QUICK_QUESTION_MAP.get(key)
    if not question:
        await callback.answer("This button does not work now.")
        return

    await callback.answer()
    if callback.message is not None:
        user = callback.from_user
        await handle_seller_question(
            callback.message,
            bot,
            pool,
            user.id,
            user.full_name or user.first_name or "Customer",
            question,
        )


@router.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def seller_text_message(message: Message, bot: Bot, pool: asyncpg.Pool) -> None:
    """Any plain text outside forms goes to manager (if ticket open) or AI seller."""
    user = message.from_user
    if user is None or not message.text:
        return

    user_name = user.full_name or user.first_name or "Customer"
    async with pool.acquire() as conn:
        ticket = await get_open_ticket(conn, user.id)

    if ticket is not None:
        await forward_customer_message(bot, pool, ticket, user.id, user_name, message.text.strip())
        return

    await handle_seller_question(
        message,
        bot,
        pool,
        user.id,
        user_name,
        message.text,
    )


@router.message(StateFilter(None), F.voice)
async def seller_voice_message(message: Message, bot: Bot, pool: asyncpg.Pool) -> None:
    """Feature 5: Transcribe voice message (up to 60s) and pass text to AI seller."""
    user = message.from_user
    voice = message.voice
    if user is None or voice is None:
        return

    user_name = user.full_name or user.first_name or "Customer"
    async with pool.acquire() as conn:
        await save_user(conn, user.id, user_name)
        ticket = await get_open_ticket(conn, user.id)

    if ticket is not None:
        await forward_customer_voice(message, bot, pool, ticket, user.id, user_name)
        return

    if voice.duration > MAX_VOICE_SECONDS:
        await message.answer("Please record not more than 60 seconds.")
        return

    tg_file = await bot.get_file(voice.file_id)
    if not tg_file.file_path:
        await message.answer("The AI is busy now. Try again in a minute or use the Catalog.")
        return

    buffer = io.BytesIO()
    await bot.download_file(tg_file.file_path, destination=buffer)
    audio_bytes = buffer.getvalue()
    mime_type = voice.mime_type or "audio/ogg"

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            user.id,
            "voice",
            transcribe_voice,
            audio_bytes,
            mime_type,
        )

    if error or result is None:
        await message.answer(
            error or "The AI is busy now. Try again in a minute or use the Catalog."
        )
        return

    spoken_text = str(result.get("text") or "").strip()
    if not spoken_text:
        await message.answer(
            "I could not hear anything. Please try again or write a text message."
        )
        return

    await message.answer(f"You said: {spoken_text}")
    await handle_seller_question(message, bot, pool, user.id, user_name, spoken_text)

