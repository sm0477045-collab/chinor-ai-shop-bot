"""Daily AI request limits and logging to ai_requests."""

from collections.abc import Awaitable, Callable
from typing import Any

import asyncpg

from config import AI_DAILY_LIMIT
from database.chat_repo import add_ai_request, count_ai_today

LIMIT_MESSAGE = "The AI limit for today is over. Please use the Catalog."
BUSY_MESSAGE = "The AI is busy now. Try again in a minute or use the Catalog."


async def run_ai(
    pool: asyncpg.Pool,
    user_id: int,
    kind: str,
    function: Callable[..., Awaitable[dict | None]],
    *args: Any,
) -> tuple[dict | None, str | None]:
    """Check daily limit, call AI without holding a DB connection, and log the request."""
    async with pool.acquire() as conn:
        used_today = await count_ai_today(conn, user_id)

    if used_today >= AI_DAILY_LIMIT:
        return None, LIMIT_MESSAGE

    result = await function(*args)

    async with pool.acquire() as conn:
        await add_ai_request(conn, user_id, kind, result is not None)

    if result is None:
        return None, BUSY_MESSAGE

    return result, None
