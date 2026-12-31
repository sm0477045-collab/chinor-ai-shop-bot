"""Orders, order_items, order_history repository (transactions)."""

from datetime import date

import asyncpg


class NotEnoughError(Exception):
    """Raised inside a transaction when product stock is insufficient."""


async def create_order(
    conn: asyncpg.Connection,
    user_id: int,
    phone: str,
    address: str,
    delivery_date: date,
) -> int | None:
    """Create an order atomically from the user's cart.

    Returns the new order ID, None if the cart is empty, or raises NotEnoughError
    if any item does not have enough stock.
    """
    async with conn.transaction():
        cart_rows = await conn.fetch(
            """
            SELECT c.size_id, c.quantity,
                   ps.size,
                   p.title, p.price
            FROM cart_items c
            JOIN product_sizes ps ON ps.id = c.size_id
            JOIN products p ON p.id = ps.product_id
            WHERE c.user_id = $1
            ORDER BY c.size_id
            FOR UPDATE OF c
            """,
            user_id,
        )
        if not cart_rows:
            return None

        order_id = await conn.fetchval(
            """
            INSERT INTO orders (user_id, phone, address, delivery_date, status)
            VALUES ($1, $2, $3, $4, 'new')
            RETURNING id
            """,
            user_id,
            phone,
            address,
            delivery_date,
        )

        for row in cart_rows:
            status = await conn.execute(
                """
                UPDATE product_sizes
                SET stock = stock - $2
                WHERE id = $1 AND stock >= $2
                """,
                row["size_id"],
                row["quantity"],
            )
            if status == "UPDATE 0":
                raise NotEnoughError(f"{row['title']}, {row['size']}")

            await conn.execute(
                """
                INSERT INTO order_items (order_id, size_id, quantity, price)
                VALUES ($1, $2, $3, $4)
                """,
                order_id,
                row["size_id"],
                row["quantity"],
                row["price"],
            )

        await conn.execute(
            """
            INSERT INTO order_history (order_id, status)
            VALUES ($1, 'new')
            """,
            order_id,
        )
        await conn.execute("DELETE FROM cart_items WHERE user_id = $1", user_id)
        await conn.execute(
            "UPDATE users SET phone = $2 WHERE telegram_id = $1 AND (phone IS NULL OR phone = '')",
            user_id,
            phone,
        )
        return order_id


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "new": {"accepted", "declined"},
    "accepted": {"sent"},
    "sent": {"delivered"},
}


async def _restore_order_stock(conn: asyncpg.Connection, order_id: int) -> None:
    """Return ordered item quantities back to product_sizes stock."""
    await conn.execute(
        """
        UPDATE product_sizes ps
        SET stock = ps.stock + oi.quantity
        FROM order_items oi
        WHERE oi.order_id = $1 AND ps.id = oi.size_id
        """,
        order_id,
    )


async def change_status(
    conn: asyncpg.Connection,
    order_id: int,
    new_status: str,
) -> int | None:
    """Change order status atomically. Return customer user_id or None if transition is forbidden."""
    async with conn.transaction():
        row = await conn.fetchrow(
            """
            SELECT user_id, status
            FROM orders
            WHERE id = $1
            FOR UPDATE
            """,
            order_id,
        )
        if row is None:
            return None

        current_status = row["status"]
        if new_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
            return None

        await conn.execute(
            "UPDATE orders SET status = $2 WHERE id = $1",
            order_id,
            new_status,
        )
        await conn.execute(
            """
            INSERT INTO order_history (order_id, status)
            VALUES ($1, $2)
            """,
            order_id,
            new_status,
        )
        if new_status == "declined":
            await _restore_order_stock(conn, order_id)

        return row["user_id"]


async def cancel_order(
    conn: asyncpg.Connection,
    order_id: int,
    user_id: int,
) -> bool:
    """Cancel a customer's own 'new' order and restore stock in one transaction."""
    async with conn.transaction():
        row = await conn.fetchrow(
            """
            SELECT id, status
            FROM orders
            WHERE id = $1 AND user_id = $2
            FOR UPDATE
            """,
            order_id,
            user_id,
        )
        if row is None or row["status"] != "new":
            return False

        await conn.execute(
            "UPDATE orders SET status = 'canceled' WHERE id = $1",
            order_id,
        )
        await conn.execute(
            """
            INSERT INTO order_history (order_id, status)
            VALUES ($1, 'canceled')
            """,
            order_id,
        )
        await _restore_order_stock(conn, order_id)
        return True


async def get_order_history(
    conn: asyncpg.Connection,
    order_id: int,
    user_id: int | None = None,
) -> list[dict]:
    """Return status change history for an order (optionally scoped to owner user_id)."""
    if user_id is not None:
        owner_ok = await conn.fetchval(
            "SELECT 1 FROM orders WHERE id = $1 AND user_id = $2",
            order_id,
            user_id,
        )
        if owner_ok is None:
            return []

    rows = await conn.fetch(
        """
        SELECT status, created_at
        FROM order_history
        WHERE order_id = $1
        ORDER BY id ASC
        """,
        order_id,
    )
    return [dict(row) for row in rows]


async def get_order_details(conn: asyncpg.Connection, order_id: int) -> dict | None:
    """Return full order details including customer name, items, and total."""
    order_row = await conn.fetchrow(
        """
        SELECT o.id, o.user_id, o.phone, o.address, o.delivery_date, o.status, o.created_at,
               u.name AS customer_name
        FROM orders o
        JOIN users u ON u.telegram_id = o.user_id
        WHERE o.id = $1
        """,
        order_id,
    )
    if order_row is None:
        return None

    item_rows = await conn.fetch(
        """
        SELECT oi.quantity, oi.price,
               ps.size,
               p.title
        FROM order_items oi
        JOIN product_sizes ps ON ps.id = oi.size_id
        JOIN products p ON p.id = ps.product_id
        WHERE oi.order_id = $1
        ORDER BY p.title, ps.size
        """,
        order_id,
    )
    items = [dict(r) for r in item_rows]
    order = dict(order_row)
    order["items"] = items
    order["total"] = sum(i["price"] * i["quantity"] for i in items)
    return order


async def get_user_orders(
    conn: asyncpg.Connection,
    user_id: int,
    limit: int = 5,
) -> list[dict]:
    """Return the user's most recent orders with their items and total."""
    order_rows = await conn.fetch(
        """
        SELECT id, phone, address, delivery_date, status, created_at
        FROM orders
        WHERE user_id = $1
        ORDER BY id DESC
        LIMIT $2
        """,
        user_id,
        limit,
    )
    if not order_rows:
        return []

    order_ids = [r["id"] for r in order_rows]
    item_rows = await conn.fetch(
        """
        SELECT oi.order_id, oi.quantity, oi.price,
               ps.size,
               p.title
        FROM order_items oi
        JOIN product_sizes ps ON ps.id = oi.size_id
        JOIN products p ON p.id = ps.product_id
        WHERE oi.order_id = ANY($1::int[])
        ORDER BY oi.order_id, p.title, ps.size
        """,
        order_ids,
    )

    items_by_order: dict[int, list[dict]] = {oid: [] for oid in order_ids}
    for row in item_rows:
        items_by_order[row["order_id"]].append(dict(row))

    result: list[dict] = []
    for o in order_rows:
        items = items_by_order.get(o["id"], [])
        total = sum(i["price"] * i["quantity"] for i in items)
        order = dict(o)
        order["items"] = items
        order["total"] = total
        result.append(order)
    return result


async def get_orders_by_status(
    conn: asyncpg.Connection,
    status: str,
    limit: int = 20,
) -> list[dict]:
    """Return orders with the given status including customer name, items, and total."""
    order_rows = await conn.fetch(
        """
        SELECT o.id, o.user_id, o.phone, o.address, o.delivery_date, o.status, o.created_at,
               u.name AS customer_name
        FROM orders o
        JOIN users u ON u.telegram_id = o.user_id
        WHERE o.status = $1
        ORDER BY o.id DESC
        LIMIT $2
        """,
        status,
        limit,
    )
    if not order_rows:
        return []

    order_ids = [r["id"] for r in order_rows]
    item_rows = await conn.fetch(
        """
        SELECT oi.order_id, oi.quantity, oi.price,
               ps.size,
               p.title
        FROM order_items oi
        JOIN product_sizes ps ON ps.id = oi.size_id
        JOIN products p ON p.id = ps.product_id
        WHERE oi.order_id = ANY($1::int[])
        ORDER BY oi.order_id, p.title, ps.size
        """,
        order_ids,
    )
    items_by_order: dict[int, list[dict]] = {oid: [] for oid in order_ids}
    for row in item_rows:
        items_by_order[row["order_id"]].append(dict(row))

    result: list[dict] = []
    for o in order_rows:
        items = items_by_order.get(o["id"], [])
        order = dict(o)
        order["items"] = items
        order["total"] = sum(i["price"] * i["quantity"] for i in items)
        result.append(order)
    return result


async def get_shop_stats(conn: asyncpg.Connection) -> dict:
    """Return shop numbers: orders by status, revenue, top 3 products, AI stats today."""
    status_rows = await conn.fetch(
        """
        SELECT status, COUNT(*) AS cnt
        FROM orders
        GROUP BY status
        """
    )
    orders_by_status = {row["status"]: row["cnt"] for row in status_rows}

    revenue = await conn.fetchval(
        """
        SELECT COALESCE(SUM(oi.quantity * oi.price), 0)
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        WHERE o.status NOT IN ('declined', 'canceled')
        """
    )

    top_rows = await conn.fetch(
        """
        SELECT p.title, SUM(oi.quantity) AS sold
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        JOIN product_sizes ps ON ps.id = oi.size_id
        JOIN products p ON p.id = ps.product_id
        WHERE o.status NOT IN ('declined', 'canceled')
        GROUP BY p.id, p.title
        ORDER BY sold DESC, p.title ASC
        LIMIT 3
        """
    )

    ai_row = await conn.fetchrow(
        """
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE is_ok = FALSE) AS errors
        FROM ai_requests
        WHERE created_at::date = CURRENT_DATE
        """
    )

    return {
        "orders_by_status": orders_by_status,
        "revenue": int(revenue or 0),
        "top_products": [dict(r) for r in top_rows],
        "ai_today": int(ai_row["total"] or 0),
        "ai_errors_today": int(ai_row["errors"] or 0),
    }

