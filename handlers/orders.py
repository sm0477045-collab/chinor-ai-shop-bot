"""My orders, order history, cancellation."""

import asyncpg
from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message

from database.orders_repo import (
    cancel_order,
    get_order_details,
    get_order_history,
    get_user_orders,
)
from keyboards import customer_order_kb
from notify import notify_admins

router = Router()


def format_order(order: dict) -> str:
    """Format a single order for the My orders screen."""
    lines = [f"Order {order['id']}: {order['status']}"]
    for item in order["items"]:
        line_sum = item["price"] * item["quantity"]
        lines.append(f"- {item['title']}, {item['size']} x {item['quantity']} = {line_sum} somoni")
    lines.append(f"Total: {order['total']} somoni")
    lines.append(f"Address: {order['address']}")
    lines.append(f"Day: {order['delivery_date'].strftime('%d.%m.%Y')}")
    return "\n".join(lines)


@router.message(F.text == "My orders")
async def show_my_orders(message: Message, pool: asyncpg.Pool) -> None:
    """Show the user's last 5 orders with History and Cancel buttons."""
    user = message.from_user
    if user is None:
        return

    async with pool.acquire() as conn:
        orders = await get_user_orders(conn, user.id, limit=5)

    if not orders:
        await message.answer("You have no orders yet.")
        return

    for order in orders:
        await message.answer(
            format_order(order),
            reply_markup=customer_order_kb(order["id"], order["status"]),
        )


@router.callback_query(F.data.startswith("order_history:"))
async def show_order_history(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Show order status change timestamps in a popup alert."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    order_id = int(raw_id)
    async with pool.acquire() as conn:
        rows = await get_order_history(conn, order_id, user_id=callback.from_user.id)

    if not rows:
        await callback.answer("History is not available for this order.", show_alert=True)
        return

    lines = [f"Order {order_id} history:"]
    for row in rows:
        ts = row["created_at"].strftime("%d.%m.%Y %H:%M")
        lines.append(f"{row['status']}: {ts}")
    await callback.answer("\n".join(lines), show_alert=True)


@router.callback_query(F.data.startswith("order_cancel:"))
async def cancel_customer_order(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Allow a customer to cancel their own 'new' order."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    order_id = int(raw_id)
    user_id = callback.from_user.id

    async with pool.acquire() as conn:
        canceled = await cancel_order(conn, order_id, user_id)
        updated_order = await get_order_details(conn, order_id) if canceled else None

    if not canceled:
        await callback.answer("This order cannot be canceled.", show_alert=True)
        return

    await callback.answer("Order canceled.")
    await notify_admins(bot, f"Order {order_id} was canceled by the customer.")

    if callback.message is not None and updated_order is not None:
        try:
            await callback.message.edit_text(
                format_order(updated_order),
                reply_markup=customer_order_kb(order_id, "canceled"),
            )
        except Exception:
            await callback.message.answer(
                format_order(updated_order),
                reply_markup=customer_order_kb(order_id, "canceled"),
            )
