"""Messages, ai_requests, tickets, missed_requests repository."""

import asyncpg


async def add_message(conn: asyncpg.Connection, user_id: int, role: str, text: str) -> None:
    """Save a chat message with role 'customer', 'seller', or 'manager'."""
    await conn.execute(
        """
        INSERT INTO messages (user_id, role, text)
        VALUES ($1, $2, $3)
        """,
        user_id,
        role,
        text,
    )


async def get_last_messages(
    conn: asyncpg.Connection,
    user_id: int,
    limit: int = 12,
) -> list[dict]:
    """Return the last `limit` messages for a user in chronological order."""
    rows = await conn.fetch(
        """
        SELECT id, role, text, created_at
        FROM messages
        WHERE user_id = $1
        ORDER BY id DESC
        LIMIT $2
        """,
        user_id,
        limit,
    )
    return [dict(row) for row in reversed(rows)]


async def clear_messages(conn: asyncpg.Connection, user_id: int) -> None:
    """Delete all chat messages for a user."""
    await conn.execute("DELETE FROM messages WHERE user_id = $1", user_id)


async def count_ai_today(conn: asyncpg.Connection, user_id: int) -> int:
    """Count AI requests made by the user today."""
    return await conn.fetchval(
        """
        SELECT COUNT(*)
        FROM ai_requests
        WHERE user_id = $1 AND created_at::date = CURRENT_DATE
        """,
        user_id,
    )


async def add_ai_request(
    conn: asyncpg.Connection,
    user_id: int,
    kind: str,
    is_ok: bool,
) -> None:
    """Log one AI request to ai_requests."""
    await conn.execute(
        """
        INSERT INTO ai_requests (user_id, kind, is_ok)
        VALUES ($1, $2, $3)
        """,
        user_id,
        kind,
        is_ok,
    )


async def add_missed(conn: asyncpg.Connection, user_id: int, text: str) -> None:
    """Record a product description that customers searched for and we did not have."""
    clean = (text or "").strip()[:200]
    if not clean:
        return
    await conn.execute(
        """
        INSERT INTO missed_requests (user_id, text)
        VALUES ($1, $2)
        """,
        user_id,
        clean,
    )


async def get_missed(conn: asyncpg.Connection, days: int = 7) -> list[dict]:
    """Return missed requests from the last `days` days with unique user counts."""
    rows = await conn.fetch(
        """
        SELECT LOWER(TRIM(text)) AS query, COUNT(DISTINCT user_id) AS people
        FROM missed_requests
        WHERE created_at >= NOW() - ($1::int * INTERVAL '1 day')
        GROUP BY LOWER(TRIM(text))
        ORDER BY people DESC, query ASC
        """,
        days,
    )
    return [dict(row) for row in rows]


async def open_ticket(conn: asyncpg.Connection, user_id: int) -> int | None:
    """Create a new open ticket if the user has no active (open/taken) ticket."""
    async with conn.transaction():
        existing = await conn.fetchval(
            """
            SELECT id
            FROM tickets
            WHERE user_id = $1 AND status IN ('open', 'taken')
            LIMIT 1
            """,
            user_id,
        )
        if existing is not None:
            return None
        return await conn.fetchval(
            """
            INSERT INTO tickets (user_id, status)
            VALUES ($1, 'open')
            RETURNING id
            """,
            user_id,
        )


async def take_ticket(
    conn: asyncpg.Connection,
    ticket_id: int,
    admin_id: int,
) -> bool:
    """Assign ticket to the first admin who clicks Take."""
    updated = await conn.fetchval(
        """
        UPDATE tickets
        SET admin_id = $2, status = 'taken'
        WHERE id = $1 AND status = 'open'
        RETURNING id
        """,
        ticket_id,
        admin_id,
    )
    return updated is not None


async def close_ticket(conn: asyncpg.Connection, ticket_id: int) -> int | None:
    """Close an open or taken ticket. Return customer user_id or None."""
    return await conn.fetchval(
        """
        UPDATE tickets
        SET status = 'closed'
        WHERE id = $1 AND status IN ('open', 'taken')
        RETURNING user_id
        """,
        ticket_id,
    )


async def get_open_ticket(conn: asyncpg.Connection, user_id: int) -> dict | None:
    """Return the user's active (open or taken) ticket, or None."""
    row = await conn.fetchrow(
        """
        SELECT id, user_id, admin_id, status, created_at
        FROM tickets
        WHERE user_id = $1 AND status IN ('open', 'taken')
        ORDER BY id DESC
        LIMIT 1
        """,
        user_id,
    )
    return dict(row) if row else None


async def get_ticket(conn: asyncpg.Connection, ticket_id: int) -> dict | None:
    """Return a ticket row by id, or None."""
    row = await conn.fetchrow(
        """
        SELECT id, user_id, admin_id, status, created_at
        FROM tickets
        WHERE id = $1
        """,
        ticket_id,
    )
    return dict(row) if row else None


async def close_user_ticket(conn: asyncpg.Connection, user_id: int) -> dict | None:
    """Close the customer's active ticket. Return dict(id, admin_id) or None."""
    row = await conn.fetchrow(
        """
        UPDATE tickets
        SET status = 'closed'
        WHERE user_id = $1 AND status IN ('open', 'taken')
        RETURNING id, admin_id
        """,
        user_id,
    )
    return dict(row) if row else None


async def get_open_tickets(conn: asyncpg.Connection) -> list[dict]:
    """Return all open and taken support tickets with customer names."""
    rows = await conn.fetch(
        """
        SELECT t.id, t.user_id, t.admin_id, t.status, t.created_at,
               u.name AS customer_name
        FROM tickets t
        JOIN users u ON u.telegram_id = t.user_id
        WHERE t.status IN ('open', 'taken')
        ORDER BY t.id ASC
        """
    )
    return [dict(row) for row in rows]


