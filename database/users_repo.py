"""Users repository (CRUD)."""

import asyncpg


async def save_user(conn: asyncpg.Connection, telegram_id: int, name: str) -> None:
    """Save a new user; leave existing users unchanged."""
    clean_name = (name or "Customer").strip()[:100]
    await conn.execute(
        """
        INSERT INTO users (telegram_id, name)
        VALUES ($1, $2)
        ON CONFLICT (telegram_id) DO NOTHING
        """,
        telegram_id,
        clean_name,
    )


async def get_user(conn: asyncpg.Connection, telegram_id: int) -> asyncpg.Record | None:
    """Return user record by Telegram ID or None."""
    return await conn.fetchrow(
        "SELECT telegram_id, name, phone, created_at FROM users WHERE telegram_id = $1",
        telegram_id,
    )


async def update_phone(conn: asyncpg.Connection, telegram_id: int, phone: str) -> None:
    """Save user's phone number."""
    await conn.execute(
        "UPDATE users SET phone = $2 WHERE telegram_id = $1",
        telegram_id,
        phone,
    )


async def get_all_user_ids(conn: asyncpg.Connection) -> list[int]:
    """Return list of all user Telegram IDs."""
    rows = await conn.fetch("SELECT telegram_id FROM users ORDER BY telegram_id")
    return [row["telegram_id"] for row in rows]
