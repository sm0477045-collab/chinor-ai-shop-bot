"""Call a manager / support ticket flow (Section 7.5)."""

import asyncpg
from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import ADMIN_IDS
from database.chat_repo import (
    add_message,
    close_ticket,
    close_user_ticket,
    get_last_messages,
    get_ticket,
    open_ticket,
    take_ticket,
)
from database.users_repo import save_user
from keyboards import (
    back_to_ai_kb,
    cancel_kb,
    main_menu_kb,
    ticket_admin_kb,
    ticket_take_kb,
)
from notify import notify_admins, send_safe
from states import SupportReplyForm

router = Router()


async def forward_customer_message(
    bot: Bot,
    pool: asyncpg.Pool,
    ticket: dict,
    user_id: int,
    user_name: str,
    text: str,
) -> None:
    """Save customer message and forward it to the responsible admin (or all if open)."""
    async with pool.acquire() as conn:
        await add_message(conn, user_id, "customer", text)

    payload = f"Question {ticket['id']} from {user_name}:\n{text}"
    if ticket["status"] == "taken" and ticket["admin_id"]:
        await send_safe(
            bot,
            ticket["admin_id"],
            payload,
            reply_markup=ticket_admin_kb(ticket["id"]),
        )
    else:
        await notify_admins(
            bot,
            payload,
            reply_markup=ticket_take_kb(ticket["id"]),
        )


async def forward_customer_photo(
    message: Message,
    bot: Bot,
    pool: asyncpg.Pool,
    ticket: dict,
    user_id: int,
    user_name: str,
) -> None:
    """Save photo note and forward the photo itself to the responsible admin."""
    caption = (message.caption or "").strip()
    note = f"Sent a photo: {caption}" if caption else "Sent a photo."
    async with pool.acquire() as conn:
        await add_message(conn, user_id, "customer", note)

    header = f"Question {ticket['id']} from {user_name}: photo"
    if ticket["status"] == "taken" and ticket["admin_id"]:
        targets = [ticket["admin_id"]]
        kb = ticket_admin_kb(ticket["id"])
    else:
        targets = list(ADMIN_IDS)
        kb = ticket_take_kb(ticket["id"])

    for admin_id in targets:
        try:
            await message.copy_to(admin_id)
            await bot.send_message(admin_id, header, reply_markup=kb)
        except Exception:
            pass


async def forward_customer_voice(
    message: Message,
    bot: Bot,
    pool: asyncpg.Pool,
    ticket: dict,
    user_id: int,
    user_name: str,
) -> None:
    """Save voice note and forward the voice message itself to the responsible admin."""
    async with pool.acquire() as conn:
        await add_message(conn, user_id, "customer", "Sent a voice message.")

    header = f"Question {ticket['id']} from {user_name}: voice message"
    if ticket["status"] == "taken" and ticket["admin_id"]:
        targets = [ticket["admin_id"]]
        kb = ticket_admin_kb(ticket["id"])
    else:
        targets = list(ADMIN_IDS)
        kb = ticket_take_kb(ticket["id"])

    for admin_id in targets:
        try:
            await message.copy_to(admin_id)
            await bot.send_message(admin_id, header, reply_markup=kb)
        except Exception:
            pass


async def _start_ticket(
    message: Message,
    bot: Bot,
    pool: asyncpg.Pool,
    user_id: int,
    user_name: str,
) -> None:
    """Open a support ticket and send the last 8 messages to all admins."""
    async with pool.acquire() as conn:
        await save_user(conn, user_id, user_name)
        ticket_id = await open_ticket(conn, user_id)
        messages = await get_last_messages(conn, user_id, limit=8) if ticket_id else []

    if ticket_id is None:
        await message.answer(
            "You already have an open question for a manager. "
            "Write your message here or go back to the AI seller.",
            reply_markup=back_to_ai_kb(),
        )
        return

    lines = [f"Question {ticket_id} from {user_name}: open"]
    if messages:
        for m in messages:
            lines.append(f"{m['role']}: {m['text']}")
    else:
        lines.append("(no previous messages)")

    await notify_admins(
        bot,
        "\n".join(lines),
        reply_markup=ticket_take_kb(ticket_id),
    )

    await message.answer(
        "I called a manager. Write your question here. "
        "The AI is silent until this talk is over.",
        reply_markup=back_to_ai_kb(),
    )


@router.message(F.text == "Call a manager")
async def call_manager_menu(message: Message, bot: Bot, pool: asyncpg.Pool) -> None:
    """Start manager support from the main menu button."""
    user = message.from_user
    if user is None:
        return
    await _start_ticket(
        message,
        bot,
        pool,
        user.id,
        user.full_name or user.first_name or "Customer",
    )


@router.callback_query(F.data == "call_manager")
async def call_manager_inline(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Start manager support from inline button under AI reply."""
    await callback.answer()
    if callback.message is None:
        return
    user = callback.from_user
    await _start_ticket(
        callback.message,
        bot,
        pool,
        user.id,
        user.full_name or user.first_name or "Customer",
    )


@router.callback_query(F.data == "ticket_back_ai")
async def customer_back_to_ai(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Customer closes the active ticket and returns to the AI seller."""
    user_id = callback.from_user.id
    async with pool.acquire() as conn:
        closed = await close_user_ticket(conn, user_id)

    await callback.answer()
    if closed and closed["admin_id"]:
        await send_safe(
            bot,
            closed["admin_id"],
            f"Question {closed['id']} was closed by the customer.",
        )

    if callback.message is not None:
        await callback.message.answer(
            "You are back with the AI seller. Ask me anything!",
            reply_markup=main_menu_kb(),
        )


@router.callback_query(
    F.from_user.id.in_(ADMIN_IDS),
    F.data.startswith("ticket_take:"),
)
async def admin_take_ticket(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """First admin to click Take becomes responsible for the ticket."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    ticket_id = int(raw_id)
    admin_id = callback.from_user.id

    async with pool.acquire() as conn:
        took = await take_ticket(conn, ticket_id, admin_id)

    if not took:
        await callback.answer("This question is already taken.", show_alert=True)
        return

    await callback.answer("You took this question.")
    if callback.message is not None:
        await callback.message.answer(
            f"Question {ticket_id} is now assigned to you.",
            reply_markup=ticket_admin_kb(ticket_id),
        )


@router.callback_query(
    F.from_user.id.in_(ADMIN_IDS),
    F.data.startswith("ticket_reply:"),
)
async def admin_start_reply(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Prompt the responsible admin to type a reply to the customer."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    ticket_id = int(raw_id)
    admin_id = callback.from_user.id

    async with pool.acquire() as conn:
        ticket = await get_ticket(conn, ticket_id)

    if not ticket or ticket["status"] != "taken" or ticket["admin_id"] != admin_id:
        await callback.answer("This button does not work now.", show_alert=True)
        return

    await state.set_state(SupportReplyForm.text)
    await state.update_data(ticket_id=ticket_id)
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            f"Write your reply for Question {ticket_id}:",
            reply_markup=cancel_kb(),
        )


@router.message(
    F.from_user.id.in_(ADMIN_IDS),
    SupportReplyForm.text,
    F.text,
)
async def admin_send_reply(
    message: Message,
    state: FSMContext,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Send admin's reply to the customer and save it in messages."""
    reply_text = (message.text or "").strip()
    if not reply_text:
        await message.answer("Please write a text reply.")
        return

    data = await state.get_data()
    ticket_id = data.get("ticket_id")
    admin_id = message.from_user.id if message.from_user else 0

    await state.clear()
    if not ticket_id:
        await message.answer("Canceled.", reply_markup=main_menu_kb())
        return

    async with pool.acquire() as conn:
        ticket = await get_ticket(conn, ticket_id)
        if ticket and ticket["status"] == "taken" and ticket["admin_id"] == admin_id:
            await add_message(conn, ticket["user_id"], "manager", reply_text)
        else:
            ticket = None

    if ticket is None:
        await message.answer(
            "This question is already closed or assigned to another admin.",
            reply_markup=main_menu_kb(),
        )
        return

    sent = await send_safe(
        bot,
        ticket["user_id"],
        f"Manager: {reply_text}",
        reply_markup=back_to_ai_kb(),
    )
    if sent:
        await message.answer(
            f"Reply sent to Question {ticket_id}.",
            reply_markup=ticket_admin_kb(ticket_id),
        )
    else:
        await message.answer(
            f"Could not deliver message to the customer for Question {ticket_id}.",
            reply_markup=main_menu_kb(),
        )


@router.callback_query(
    F.from_user.id.in_(ADMIN_IDS),
    F.data.startswith("ticket_close:"),
)
async def admin_close_ticket(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Close a ticket from the admin side and re-enable the AI seller."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    ticket_id = int(raw_id)
    admin_id = callback.from_user.id

    async with pool.acquire() as conn:
        ticket = await get_ticket(conn, ticket_id)
        if not ticket or ticket["status"] == "closed":
            customer_id = None
        elif ticket["status"] == "taken" and ticket["admin_id"] != admin_id:
            await callback.answer("This question is assigned to another admin.", show_alert=True)
            return
        else:
            customer_id = await close_ticket(conn, ticket_id)

    if customer_id is None:
        await callback.answer("This question is already closed.", show_alert=True)
        return

    await callback.answer("Closed.")
    await send_safe(
        bot,
        customer_id,
        "The manager closed this question. The AI seller is back to help you!",
        reply_markup=main_menu_kb(),
    )
    if callback.message is not None:
        await callback.message.answer(f"Question {ticket_id} is closed.")


@router.callback_query(
    F.from_user.id.in_(ADMIN_IDS),
    F.data.startswith("ticket_draft:"),
)
async def admin_ai_draft(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Feature 8: Generate a reply draft visible ONLY to the manager."""
    from aiogram.utils.chat_action import ChatActionSender

    from ai.limits import run_ai
    from ai.owner import draft_manager_reply

    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    ticket_id = int(raw_id)
    admin_id = callback.from_user.id

    async with pool.acquire() as conn:
        ticket = await get_ticket(conn, ticket_id)
        if not ticket or ticket["status"] != "taken" or ticket["admin_id"] != admin_id:
            await callback.answer("This button does not work now.", show_alert=True)
            return
        messages = await get_last_messages(conn, ticket["user_id"], limit=12)

    await callback.answer()
    if callback.message is None:
        return

    async with ChatActionSender.typing(chat_id=callback.message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            admin_id,
            "draft",
            draft_manager_reply,
            messages,
        )

    if error or result is None:
        await callback.message.answer(
            error or "The AI is busy now. Try again in a minute."
        )
        return

    draft = str(result.get("draft") or "").strip()
    if not draft:
        await callback.message.answer("Could not generate a draft right now.")
        return

    await callback.message.answer(
        f"AI draft for Question {ticket_id} (only you see this):\n{draft}",
        reply_markup=ticket_admin_kb(ticket_id),
    )

