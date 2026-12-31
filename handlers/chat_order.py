"""Order creation from chat history (Feature 4)."""

from datetime import date

import asyncpg
from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.utils.chat_action import ChatActionSender

from ai.customer import extract_order_from_chat
from ai.limits import run_ai
from checks import check_order, is_phone, read_day
from database.cart_repo import replace_cart
from database.chat_repo import get_last_messages
from database.products_repo import get_all_products
from handlers.checkout import ask_next
from keyboards import chat_order_confirm_kb
from states import ChatOrderForm

router = Router()


@router.callback_query(F.data == "chat_order_start")
async def start_chat_order(
    callback: CallbackQuery,
    state: FSMContext,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Extract an order draft from recent chat history and show summary for confirmation."""
    user_id = callback.from_user.id
    message = callback.message
    if message is None:
        await callback.answer("This button does not work now.")
        return

    async with pool.acquire() as conn:
        messages = await get_last_messages(conn, user_id, limit=12)
        products = await get_all_products(conn)

    if not messages:
        await callback.answer("Your chat is empty.", show_alert=True)
        return

    today = date.today()
    await callback.answer()

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            user_id,
            "order",
            extract_order_from_chat,
            messages,
            products,
            today.isoformat(),
        )

    if error or result is None:
        await message.answer(
            error or "The AI is busy now. Try again in a minute or use the Catalog."
        )
        return

    good, problems = check_order(result.get("items"), products)

    raw_phone = result.get("phone")
    phone = (
        raw_phone.strip()
        if isinstance(raw_phone, str) and is_phone(raw_phone)
        else None
    )

    raw_address = result.get("address")
    if isinstance(raw_address, str):
        clean_addr = raw_address.strip()
        address = clean_addr if 0 < len(clean_addr) <= 200 else None
    else:
        address = None

    raw_day = result.get("day")
    parsed_day = read_day(raw_day, today) if isinstance(raw_day, str) else None
    day_iso = parsed_day.isoformat() if parsed_day is not None else None

    if not good:
        lines = ["I could not find items ready to order."]
        if problems:
            lines.extend(problems)
        else:
            lines.append("Please tell me the product name and size in chat.")
        await message.answer("\n".join(lines))
        return

    lines = ["I understood your order:"]
    total = 0
    for item in good:
        line_sum = item["price"] * item["quantity"]
        total += line_sum
        lines.append(
            f"{item['title']}, {item['size']} x {item['quantity']} = {line_sum} somoni"
        )
    lines.append(f"Total: {total} somoni")

    if problems:
        lines.extend(problems)

    lines.append("These products will replace your cart. Is it right?")

    await state.set_state(ChatOrderForm.confirm)
    await state.set_data(
        {
            "chat_order_items": good,
            "phone": phone,
            "address": address,
            "day": day_iso,
        }
    )
    await message.answer("\n".join(lines), reply_markup=chat_order_confirm_kb())


@router.callback_query(ChatOrderForm.confirm, F.data == "chat_order_yes")
async def confirm_chat_order(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Replace the cart with parsed items and continue checkout with ask_next."""
    data = await state.get_data()
    items = data.get("chat_order_items") or []
    phone = data.get("phone")
    address = data.get("address")
    day_iso = data.get("day")
    user_id = callback.from_user.id

    if not items:
        await state.clear()
        await callback.answer("This button does not work now.", show_alert=True)
        return

    async with pool.acquire() as conn:
        await replace_cart(conn, user_id, items)

    checkout_data: dict[str, str] = {}
    if phone:
        checkout_data["phone"] = phone
    if address:
        checkout_data["address"] = address
    if day_iso:
        checkout_data["day"] = day_iso

    await state.set_state(None)
    await state.set_data(checkout_data)
    await callback.answer()
    if callback.message is not None:
        await ask_next(callback.message, state, pool, user_id)


@router.callback_query(ChatOrderForm.confirm, F.data == "chat_order_no")
async def cancel_chat_order(callback: CallbackQuery, state: FSMContext) -> None:
    """Cancel chat-to-order draft without modifying the cart."""
    await state.clear()
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            "Okay, nothing was changed. You can continue chatting or use the Catalog."
        )
