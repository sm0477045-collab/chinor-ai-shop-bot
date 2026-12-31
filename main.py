"""Entry point: bot startup, DB pool, router registration."""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from config import ADMIN_IDS, BOT_TOKEN
from database.db import create_pool, create_tables
from database.users_repo import save_user
from handlers import (
    admin,
    admin_products,
    cart,
    catalog,
    chat_order,
    checkout,
    common,
    orders,
    other,
    picker,
    seller,
    support,
)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)

    pool = await create_pool()
    async with pool.acquire() as conn:
        await create_tables(conn)
        for admin_id in ADMIN_IDS:
            await save_user(conn, admin_id, f"Admin {admin_id}")
    logging.info("Database tables checked and %d admin(s) synced.", len(ADMIN_IDS))

    if not BOT_TOKEN:
        logging.warning("BOT_TOKEN is empty. Tables are created; add BOT_TOKEN to .env to start polling.")
        await pool.close()
        return

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp["pool"] = pool

    # Router order: common first, ..., seller second to last, other last.
    dp.include_router(common.router)
    dp.include_router(catalog.router)
    dp.include_router(cart.router)
    dp.include_router(checkout.router)
    dp.include_router(orders.router)
    dp.include_router(chat_order.router)
    dp.include_router(support.router)
    dp.include_router(admin.router)
    dp.include_router(admin_products.router)
    dp.include_router(picker.router)
    dp.include_router(seller.router)
    dp.include_router(other.router)

    try:
        await dp.start_polling(bot)
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
