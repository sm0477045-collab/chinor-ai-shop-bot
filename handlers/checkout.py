"""Order checkout FSM and confirmation."""

from datetime import date

import asyncpg
from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from checks import is_phone, read_day
from database.cart_repo import get_cart
from database.chat_repo import clear_messages
from database.orders_repo import NotEnoughError, create_order, get_order_details
from database.users_repo import get_user
from handlers.cart import format_cart
from keyboards import (
    admin_order_kb,
    cancel_kb,
    checkout_confirm_kb,
    delivery_days_kb,
    main_menu_kb,
)
from notify import notify_admins
from states import CheckoutForm

router = Router()


async def ask_next(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
    user_id: int,
) -> None:
    """Inspect checkout state and ask for the first missing field or show Confirm."""
    data = await state.get_data()

    phone = data.get("phone")
    if not phone:
        async with pool.acquire() as conn:
            user = await get_user(conn, user_id)
        if user and user["phone"] and is_phone(user["phone"]):
            phone = user["phone"]
            await state.update_data(phone=phone)
        else:
            await state.set_state(CheckoutForm.phone)
            await message.answer(
                "Your phone? 9 digits, for example 901234567.",
                reply_markup=cancel_kb(),
            )
            return

    address = data.get("address")
    if not address:
        await state.set_state(CheckoutForm.address)
        await message.answer("Delivery address?", reply_markup=cancel_kb())
        return

    day_str = data.get("day")
    if not day_str:
        await state.set_state(CheckoutForm.day)
        await message.answer(
            "Choose a day:",
            reply_markup=delivery_days_kb(date.today()),
        )
        return

    async with pool.acquire() as conn:
        items = await get_cart(conn, user_id)

    if not items:
        await state.clear()
        await message.answer("Your cart is empty.", reply_markup=main_menu_kb())
        return

    parsed_day = date.fromisoformat(day_str)
    summary = (
        f"{format_cart(items)}\n"
        f"Phone: {phone}\n"
        f"Address: {address}\n"
        f"Day: {parsed_day.strftime('%d.%m.%Y')}\n"
        f"Is it right? You can change something."
    )
    await state.set_state(CheckoutForm.confirm)
    await message.answer(summary, reply_markup=checkout_confirm_kb())


@router.callback_query(F.data == "checkout_start")
async def start_checkout(callback: CallbackQuery, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Start checkout from the Cart screen."""
    user_id = callback.from_user.id
    async with pool.acquire() as conn:
        items = await get_cart(conn, user_id)

    if not items:
        await callback.answer("Your cart is empty.", show_alert=True)
        return

    await state.clear()
    await callback.answer()
    if callback.message is not None:
        await ask_next(callback.message, state, pool, user_id)


@router.message(CheckoutForm.phone, F.text)
async def process_phone(message: Message, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Validate phone number (exactly 9 digits)."""
    phone = (message.text or "").strip()
    if not is_phone(phone):
        await message.answer("Please enter exactly 9 digits, for example 901234567.")
        return

    await state.update_data(phone=phone)
    await ask_next(message, state, pool, message.from_user.id)


@router.message(CheckoutForm.address, F.text)
async def process_address(message: Message, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Validate delivery address (up to 200 characters)."""
    address = (message.text or "").strip()
    if not address or len(address) > 200:
        await message.answer("Please enter an address up to 200 characters.")
        return

    await state.update_data(address=address)
    await ask_next(message, state, pool, message.from_user.id)


@router.callback_query(CheckoutForm.day, F.data.startswith("day:"))
async def process_day(callback: CallbackQuery, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Validate selected delivery day."""
    raw_day = callback.data.split(":", 1)[1]
    parsed = read_day(raw_day, date.today())
    if parsed is None:
        await callback.answer("Please choose one of the days below.", show_alert=True)
        return

    await state.update_data(day=parsed.isoformat())
    await callback.answer()
    if callback.message is not None:
        await ask_next(callback.message, state, pool, callback.from_user.id)


@router.callback_query(CheckoutForm.confirm, F.data == "edit_phone")
async def edit_phone(callback: CallbackQuery, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Clear only phone and ask again."""
    await state.update_data(phone=None)
    await callback.answer()
    if callback.message is not None:
        await state.set_state(CheckoutForm.phone)
        await callback.message.answer(
            "Your phone? 9 digits, for example 901234567.",
            reply_markup=cancel_kb(),
        )


@router.callback_query(CheckoutForm.confirm, F.data == "edit_address")
async def edit_address(callback: CallbackQuery, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Clear only address and ask again."""
    await state.update_data(address=None)
    await callback.answer()
    if callback.message is not None:
        await ask_next(callback.message, state, pool, callback.from_user.id)


@router.callback_query(CheckoutForm.confirm, F.data == "edit_day")
async def edit_day(callback: CallbackQuery, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Clear only delivery day and ask again."""
    await state.update_data(day=None)
    await callback.answer()
    if callback.message is not None:
        await ask_next(callback.message, state, pool, callback.from_user.id)


@router.callback_query(CheckoutForm.confirm, F.data == "checkout_confirm")
async def confirm_checkout(
    callback: CallbackQuery,
    state: FSMContext,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Create the order inside one transaction and clear AI chat history."""
    data = await state.get_data()
    phone = data.get("phone")
    address = data.get("address")
    day_str = data.get("day")
    user_id = callback.from_user.id

    if not phone or not address or not day_str:
        await callback.answer()
        if callback.message is not None:
            await ask_next(callback.message, state, pool, user_id)
        return

    delivery_date = date.fromisoformat(day_str)

    try:
        async with pool.acquire() as conn:
            order_id = await create_order(conn, user_id, phone, address, delivery_date)
            order = None
            if order_id is not None:
                await clear_messages(conn, user_id)
                order = await get_order_details(conn, order_id)
    except NotEnoughError as exc:
        await state.clear()
        await callback.answer()
        if callback.message is not None:
            await callback.message.answer(
                f"Sorry, not enough in the shop: {exc}. Please change the Cart.",
                reply_markup=main_menu_kb(),
            )
        return

    if order_id is None:
        await state.clear()
        await callback.answer("Your cart is empty.", show_alert=True)
        return

    await state.clear()
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            f"Thank you! Your order number is {order_id}.",
            reply_markup=main_menu_kb(),
        )

    if order is not None:
        lines = [f"Order {order_id}: new"]
        for item in order["items"]:
            lines.append(f"{item['title']}, {item['size']} x {item['quantity']}")
        lines.append(f"Total: {order['total']} somoni")
        lines.append(f"Customer: {order['customer_name']}, {order['phone']}")
        lines.append(f"Address: {order['address']}")
        lines.append(f"Day: {order['delivery_date'].strftime('%d.%m.%Y')}")
        await notify_admins(
            bot,
            "\n".join(lines),
            reply_markup=admin_order_kb(order_id, "new"),
        )
