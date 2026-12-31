"""Cart items repository."""

import asyncpg


async def add_to_cart(conn: asyncpg.Connection, user_id: int, size_id: int) -> int | None:
    """Add 1 item of size_id to user's cart. Return new quantity or None if out of stock."""
    async with conn.transaction():
        size_row = await conn.fetchrow(
            """
            SELECT ps.stock
            FROM product_sizes ps
            JOIN products p ON p.id = ps.product_id
            WHERE ps.id = $1 AND p.is_active = TRUE
            """,
            size_id,
        )
        if not size_row or size_row["stock"] <= 0:
            return None

        stock = size_row["stock"]
        current_qty = await conn.fetchval(
            """
            SELECT quantity
            FROM cart_items
            WHERE user_id = $1 AND size_id = $2
            FOR UPDATE
            """,
            user_id,
            size_id,
        )

        if current_qty is None:
            await conn.execute(
                """
                INSERT INTO cart_items (user_id, size_id, quantity)
                VALUES ($1, $2, 1)
                """,
                user_id,
                size_id,
            )
            return 1

        if current_qty + 1 > stock:
            return None

        new_qty = await conn.fetchval(
            """
            UPDATE cart_items
            SET quantity = quantity + 1
            WHERE user_id = $1 AND size_id = $2
            RETURNING quantity
            """,
            user_id,
            size_id,
        )
        return new_qty


async def remove_one(conn: asyncpg.Connection, user_id: int, size_id: int) -> int:
    """Decrease quantity by 1 or delete row when it reaches 0. Return remaining quantity."""
    async with conn.transaction():
        current_qty = await conn.fetchval(
            """
            SELECT quantity
            FROM cart_items
            WHERE user_id = $1 AND size_id = $2
            FOR UPDATE
            """,
            user_id,
            size_id,
        )
        if current_qty is None:
            return 0
        if current_qty <= 1:
            await conn.execute(
                "DELETE FROM cart_items WHERE user_id = $1 AND size_id = $2",
                user_id,
                size_id,
            )
            return 0
        return await conn.fetchval(
            """
            UPDATE cart_items
            SET quantity = quantity - 1
            WHERE user_id = $1 AND size_id = $2
            RETURNING quantity
            """,
            user_id,
            size_id,
        )


async def get_cart(conn: asyncpg.Connection, user_id: int) -> list[dict]:
    """Return user's cart items with product title, size, price, and stock."""
    rows = await conn.fetch(
        """
        SELECT c.size_id, c.quantity,
               ps.size, ps.stock,
               p.id AS product_id, p.title, p.price
        FROM cart_items c
        JOIN product_sizes ps ON ps.id = c.size_id
        JOIN products p ON p.id = ps.product_id
        WHERE c.user_id = $1
        ORDER BY p.title, ps.size
        """,
        user_id,
    )
    return [dict(row) for row in rows]


async def clear_cart(conn: asyncpg.Connection, user_id: int) -> None:
    """Remove all items from user's cart."""
    await conn.execute("DELETE FROM cart_items WHERE user_id = $1", user_id)


async def replace_cart(
    conn: asyncpg.Connection,
    user_id: int,
    items: list[dict],
) -> None:
    """Replace user's entire cart with the given items in a single transaction."""
    async with conn.transaction():
        await conn.execute("DELETE FROM cart_items WHERE user_id = $1", user_id)
        for item in items:
            await conn.execute(
                """
                INSERT INTO cart_items (user_id, size_id, quantity)
                VALUES ($1, $2, $3)
                """,
                user_id,
                item["size_id"],
                item["quantity"],
            )

