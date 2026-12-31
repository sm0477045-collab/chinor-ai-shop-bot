"""Shopping cart handlers."""

import asyncpg
from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from database.cart_repo import add_to_cart, clear_cart, get_cart, remove_one
from keyboards import cart_kb

router = Router()


def format_cart(items: list[dict]) -> str:
    """Format cart items and total price for display."""
    if not items:
        return "Your cart is empty."

    lines = ["Your cart:"]
    total = 0
    for item in items:
        line_sum = item["price"] * item["quantity"]
        total += line_sum
        lines.append(f"{item['title']}, {item['size']} x {item['quantity']} = {line_sum} somoni")
    lines.append(f"Total: {total} somoni")
    return "\n".join(lines)


async def _refresh_cart_message(callback: CallbackQuery, items: list[dict]) -> None:
    """Edit the cart message in place after an action."""
    if callback.message is None:
        return
    if not items:
        await callback.message.edit_text("Your cart is empty.", reply_markup=None)
    else:
        await callback.message.edit_text(format_cart(items), reply_markup=cart_kb(items))


@router.message(F.text == "Cart")
async def show_cart(message: Message, pool: asyncpg.Pool) -> None:
    """Show the user's shopping cart."""
    user = message.from_user
    if user is None:
        return

    async with pool.acquire() as conn:
        items = await get_cart(conn, user.id)

    if not items:
        await message.answer("Your cart is empty.")
        return

    await message.answer(format_cart(items), reply_markup=cart_kb(items))


@router.callback_query(F.data.startswith("cart_dec:"))
async def cart_decrease(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Decrease item quantity by 1 (removes item when it hits 0)."""
    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("This button does not work now.")
        return

    size_id = int(parts[1])
    user_id = callback.from_user.id

    async with pool.acquire() as conn:
        await remove_one(conn, user_id, size_id)
        items = await get_cart(conn, user_id)

    await _refresh_cart_message(callback, items)
    await callback.answer()


@router.callback_query(F.data.startswith("cart_inc:"))
async def cart_increase(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Increase item quantity by 1 up to available stock."""
    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("This button does not work now.")
        return

    size_id = int(parts[1])
    user_id = callback.from_user.id

    async with pool.acquire() as conn:
        new_qty = await add_to_cart(conn, user_id, size_id)
        if new_qty is None:
            await callback.answer("We do not have more of this size.", show_alert=True)
            return
        items = await get_cart(conn, user_id)

    await _refresh_cart_message(callback, items)
    await callback.answer()


@router.callback_query(F.data == "cart_clear")
async def cart_clear(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Clear all items from the user's cart."""
    user_id = callback.from_user.id

    async with pool.acquire() as conn:
        await clear_cart(conn, user_id)

    await _refresh_cart_message(callback, [])
    await callback.answer("Cart cleared.")
