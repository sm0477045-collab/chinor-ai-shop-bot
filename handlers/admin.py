"""Admin panel: orders, tickets, stats, missed requests, AI report."""

import asyncpg
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from config import ADMIN_IDS
from database.chat_repo import get_missed, get_open_tickets
from database.orders_repo import change_status, get_orders_by_status, get_shop_stats
from keyboards import (
    admin_order_kb,
    admin_panel_kb,
    ticket_admin_kb,
    ticket_take_kb,
)
from notify import send_safe

router = Router()
router.message.filter(F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))

STATUS_MESSAGES = {
    "accepted": "Your order {order_id} is accepted!",
    "sent": "Your order {order_id} is on the way.",
    "delivered": "Your order {order_id} is delivered. Thank you!",
    "declined": "Sorry, your order {order_id} was declined.",
}


def format_admin_order(order: dict) -> str:
    """Format an order card for the admin panel."""
    lines = [f"Order {order['id']}: {order['status']}"]
    for item in order["items"]:
        lines.append(f"{item['title']}, {item['size']} x {item['quantity']}")
    lines.append(f"Total: {order['total']} somoni")
    lines.append(f"Customer: {order['customer_name']}, {order['phone']}")
    lines.append(f"Address: {order['address']}")
    lines.append(f"Day: {order['delivery_date'].strftime('%d.%m.%Y')}")
    return "\n".join(lines)


@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    """Show the 10-button admin panel (non-admins fall through to unknown command)."""
    await message.answer("Admin panel:", reply_markup=admin_panel_kb())


@router.callback_query(F.data.startswith("adm_orders:"))
async def list_orders_by_status(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """List orders with the selected status and transition buttons."""
    status = callback.data.split(":", 1)[1]
    if status not in {"new", "accepted", "sent"}:
        await callback.answer("This button does not work now.")
        return

    async with pool.acquire() as conn:
        orders = await get_orders_by_status(conn, status, limit=20)

    await callback.answer()
    if callback.message is None:
        return

    if not orders:
        await callback.message.answer(f"No {status} orders.")
        return

    for order in orders:
        await callback.message.answer(
            format_admin_order(order),
            reply_markup=admin_order_kb(order["id"], order["status"]),
        )


@router.callback_query(F.data == "adm_questions")
async def list_open_questions(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """List all open and taken customer questions."""
    async with pool.acquire() as conn:
        tickets = await get_open_tickets(conn)

    await callback.answer()
    if callback.message is None:
        return

    if not tickets:
        await callback.message.answer("No open questions.")
        return

    for t in tickets:
        kb = (
            ticket_take_kb(t["id"])
            if t["status"] == "open"
            else ticket_admin_kb(t["id"])
        )
        await callback.message.answer(
            f"Question {t['id']} from {t['customer_name']}: {t['status']}",
            reply_markup=kb,
        )


@router.callback_query(F.data == "adm_missed")
async def list_missed_requests(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Show what customers searched for in the last 7 days and did not find."""
    async with pool.acquire() as conn:
        rows = await get_missed(conn, days=7)

    await callback.answer()
    if callback.message is None:
        return

    if not rows:
        await callback.message.answer("No missed requests in the last 7 days.")
        return

    lines = ["Customers asked for it in the last 7 days, and we do not have it (people):"]
    for row in rows:
        lines.append(f"{row['query']}: {row['people']}")
    await callback.message.answer("\n".join(lines))


@router.callback_query(F.data == "adm_numbers")
async def show_numbers(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Show shop statistics: orders by status, revenue, top-3 products, AI stats today."""
    async with pool.acquire() as conn:
        stats = await get_shop_stats(conn)

    await callback.answer()
    if callback.message is None:
        return

    lines = ["Shop numbers:"]
    statuses = ["new", "accepted", "sent", "delivered", "declined", "canceled"]
    lines.append("Orders by status:")
    for st in statuses:
        lines.append(f"- {st}: {stats['orders_by_status'].get(st, 0)}")

    lines.append(f"Revenue (active + delivered): {stats['revenue']} somoni")

    lines.append("Top 3 products:")
    if stats["top_products"]:
        for idx, p in enumerate(stats["top_products"], start=1):
            lines.append(f"{idx}. {p['title']}: {p['sold']}")
    else:
        lines.append("- no sales yet")

    lines.append(
        f"AI today: {stats['ai_today']} requests, {stats['ai_errors_today']} errors"
    )
    await callback.message.answer("\n".join(lines))


@router.callback_query(F.data == "adm_ai_report")
async def show_ai_report(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Feature 9: SQL numbers + 7-day missed list + 3 AI tips (numbers shown even if AI fails)."""
    from aiogram.utils.chat_action import ChatActionSender

    from ai.limits import run_ai
    from ai.owner import generate_owner_report

    async with pool.acquire() as conn:
        stats = await get_shop_stats(conn)
        missed = await get_missed(conn, days=7)

    await callback.answer()
    if callback.message is None:
        return

    lines = ["Shop numbers:"]
    statuses = ["new", "accepted", "sent", "delivered", "declined", "canceled"]
    for st in statuses:
        lines.append(f"- {st}: {stats['orders_by_status'].get(st, 0)}")
    lines.append(f"Revenue (active + delivered): {stats['revenue']} somoni")
    if stats["top_products"]:
        top_str = ", ".join(f"{p['title']} ({p['sold']})" for p in stats["top_products"])
        lines.append(f"Top 3 products: {top_str}")
    lines.append(
        f"AI today: {stats['ai_today']} requests, {stats['ai_errors_today']} errors"
    )
    if missed:
        missed_str = ", ".join(f"{m['query']} ({m['people']})" for m in missed)
        lines.append(f"Not found (7 days): {missed_str}")
    else:
        lines.append("Not found (7 days): none")

    async with ChatActionSender.typing(chat_id=callback.message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            callback.from_user.id,
            "report",
            generate_owner_report,
            stats,
            missed,
        )

    if error or result is None:
        lines.append("")
        lines.append(error or "The AI is busy now. Numbers are shown above.")
    else:
        summary = str(result.get("summary") or "").strip()
        tips = [str(t).strip() for t in (result.get("tips") or []) if str(t).strip()][:3]
        if summary:
            lines.append("")
            lines.append(f"AI summary: {summary}")
        if tips:
            lines.append("3 tips:")
            for idx, tip in enumerate(tips, start=1):
                lines.append(f"{idx}. {tip}")

    await callback.message.answer("\n".join(lines))


@router.callback_query(F.data.startswith("order_status:"))
async def admin_change_order_status(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Transition an order status and notify the customer."""
    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit():
        await callback.answer("This button does not work now.")
        return

    order_id = int(parts[1])
    new_status = parts[2]
    if new_status not in STATUS_MESSAGES:
        await callback.answer("This button does not work now.")
        return

    async with pool.acquire() as conn:
        customer_id = await change_status(conn, order_id, new_status)

    if customer_id is None:
        await callback.answer("Somebody already changed this order.", show_alert=True)
        return

    await callback.answer(f"Order {order_id}: {new_status}")
    await send_safe(
        bot,
        customer_id,
        STATUS_MESSAGES[new_status].format(order_id=order_id),
    )

    if callback.message is not None:
        new_kb = admin_order_kb(order_id, new_status)
        try:
            await callback.message.edit_reply_markup(reply_markup=new_kb)
        except Exception:
            pass
