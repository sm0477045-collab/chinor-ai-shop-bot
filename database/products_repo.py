"""Categories, products, sizes, favorites repository."""

from collections import defaultdict

import asyncpg


async def get_categories(conn: asyncpg.Connection) -> list[dict]:
    """Return all categories ordered by id."""
    rows = await conn.fetch("SELECT id, title FROM categories ORDER BY id")
    return [dict(row) for row in rows]


async def get_category(conn: asyncpg.Connection, category_id: int) -> dict | None:
    """Return a single category by id or None."""
    row = await conn.fetchrow("SELECT id, title FROM categories WHERE id = $1", category_id)
    return dict(row) if row else None


async def count_products_in_category(conn: asyncpg.Connection, category_id: int) -> int:
    """Return count of active products in a category."""
    return await conn.fetchval(
        "SELECT COUNT(*) FROM products WHERE category_id = $1 AND is_active = TRUE",
        category_id,
    )


async def get_page(
    conn: asyncpg.Connection,
    category_id: int,
    page: int,
    page_size: int = 4,
) -> list[dict]:
    """Return one page of active products in a category using LIMIT and OFFSET."""
    offset = max(page - 1, 0) * page_size
    rows = await conn.fetch(
        """
        SELECT id, category_id, title, description, color, gender, price, photo_id, is_active
        FROM products
        WHERE category_id = $1 AND is_active = TRUE
        ORDER BY id
        LIMIT $2 OFFSET $3
        """,
        category_id,
        page_size,
        offset,
    )
    return [dict(row) for row in rows]


async def get_product(conn: asyncpg.Connection, product_id: int) -> dict | None:
    """Return one active product with its sizes list, or None."""
    row = await conn.fetchrow(
        """
        SELECT p.id, p.category_id, c.title AS category, p.title, p.description,
               p.color, p.gender, p.price, p.photo_id, p.is_active
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.id = $1 AND p.is_active = TRUE
        """,
        product_id,
    )
    if not row:
        return None

    size_rows = await conn.fetch(
        """
        SELECT id, size, stock
        FROM product_sizes
        WHERE product_id = $1
        ORDER BY id
        """,
        product_id,
    )
    product = dict(row)
    product["sizes"] = [dict(s) for s in size_rows]
    return product


async def get_all_products(conn: asyncpg.Connection) -> list[dict]:
    """Return all active products with their sizes lists."""
    product_rows = await conn.fetch(
        """
        SELECT p.id, p.category_id, c.title AS category, p.title, p.description,
               p.color, p.gender, p.price, p.photo_id, p.is_active
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.is_active = TRUE
        ORDER BY p.id
        """
    )
    if not product_rows:
        return []

    size_rows = await conn.fetch(
        """
        SELECT id, product_id, size, stock
        FROM product_sizes
        ORDER BY id
        """
    )
    sizes_by_product: dict[int, list[dict]] = defaultdict(list)
    for s in size_rows:
        sizes_by_product[s["product_id"]].append(
            {"id": s["id"], "size": s["size"], "stock": s["stock"]}
        )

    result: list[dict] = []
    for row in product_rows:
        item = dict(row)
        item["sizes"] = sizes_by_product.get(row["id"], [])
        result.append(item)
    return result


async def is_favorite(conn: asyncpg.Connection, user_id: int, product_id: int) -> bool:
    """Return True if product is in the user's favorites."""
    exists = await conn.fetchval(
        """
        SELECT 1
        FROM favorites
        WHERE user_id = $1 AND product_id = $2
        """,
        user_id,
        product_id,
    )
    return exists is not None


async def toggle_favorite(conn: asyncpg.Connection, user_id: int, product_id: int) -> bool:
    """Add or remove product from favorites. Return True if now favorited, False if removed."""
    async with conn.transaction():
        deleted = await conn.fetchval(
            """
            DELETE FROM favorites
            WHERE user_id = $1 AND product_id = $2
            RETURNING product_id
            """,
            user_id,
            product_id,
        )
        if deleted is not None:
            return False
        await conn.execute(
            """
            INSERT INTO favorites (user_id, product_id)
            VALUES ($1, $2)
            ON CONFLICT DO NOTHING
            """,
            user_id,
            product_id,
        )
        return True


async def get_favorites(conn: asyncpg.Connection, user_id: int) -> list[dict]:
    """Return user's active favorite products."""
    rows = await conn.fetch(
        """
        SELECT p.id, p.title, p.price
        FROM favorites f
        JOIN products p ON p.id = f.product_id
        WHERE f.user_id = $1 AND p.is_active = TRUE
        ORDER BY p.title
        """,
        user_id,
    )
    return [dict(row) for row in rows]


async def get_all_products_admin(conn: asyncpg.Connection) -> list[dict]:
    """Return all products (including hidden) with category title and sizes."""
    product_rows = await conn.fetch(
        """
        SELECT p.id, p.category_id, c.title AS category, p.title, p.description,
               p.color, p.gender, p.price, p.photo_id, p.is_active
        FROM products p
        JOIN categories c ON c.id = p.category_id
        ORDER BY p.id
        """
    )
    if not product_rows:
        return []

    size_rows = await conn.fetch(
        """
        SELECT id, product_id, size, stock
        FROM product_sizes
        ORDER BY id
        """
    )
    sizes_by_product: dict[int, list[dict]] = defaultdict(list)
    for s in size_rows:
        sizes_by_product[s["product_id"]].append(
            {"id": s["id"], "size": s["size"], "stock": s["stock"]}
        )

    result: list[dict] = []
    for row in product_rows:
        item = dict(row)
        item["sizes"] = sizes_by_product.get(row["id"], [])
        result.append(item)
    return result


async def get_product_admin(conn: asyncpg.Connection, product_id: int) -> dict | None:
    """Return one product (active or hidden) with its sizes list."""
    row = await conn.fetchrow(
        """
        SELECT p.id, p.category_id, c.title AS category, p.title, p.description,
               p.color, p.gender, p.price, p.photo_id, p.is_active
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.id = $1
        """,
        product_id,
    )
    if not row:
        return None

    size_rows = await conn.fetch(
        """
        SELECT id, size, stock
        FROM product_sizes
        WHERE product_id = $1
        ORDER BY id
        """,
        product_id,
    )
    product = dict(row)
    product["sizes"] = [dict(s) for s in size_rows]
    return product


async def update_product_price(
    conn: asyncpg.Connection,
    product_id: int,
    price: int,
) -> bool:
    """Update product price and return True if product existed."""
    status = await conn.execute(
        "UPDATE products SET price = $2 WHERE id = $1",
        product_id,
        price,
    )
    return status == "UPDATE 1"


async def update_product_sizes(
    conn: asyncpg.Connection,
    product_id: int,
    sizes: list[tuple[str, int]],
) -> None:
    """Upsert size stock counts for a product in a single transaction."""
    async with conn.transaction():
        for size, stock in sizes:
            await conn.execute(
                """
                INSERT INTO product_sizes (product_id, size, stock)
                VALUES ($1, $2, $3)
                ON CONFLICT (product_id, size)
                DO UPDATE SET stock = EXCLUDED.stock
                """,
                product_id,
                size,
                stock,
            )


async def toggle_product_active(
    conn: asyncpg.Connection,
    product_id: int,
) -> bool | None:
    """Toggle product is_active flag and return the new boolean value."""
    return await conn.fetchval(
        """
        UPDATE products
        SET is_active = NOT is_active
        WHERE id = $1
        RETURNING is_active
        """,
        product_id,
    )


async def create_product(
    conn: asyncpg.Connection,
    data: dict,
    sizes: list[tuple[str, int]],
) -> int:
    """Create a product with its sizes in one transaction and return its id."""
    async with conn.transaction():
        product_id = await conn.fetchval(
            """
            INSERT INTO products (
                category_id, title, description, color, gender, price, photo_id, is_active
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE)
            RETURNING id
            """,
            data["category_id"],
            data["title"],
            data["description"],
            data["color"],
            data["gender"],
            data["price"],
            data.get("photo_id"),
        )
        for size, stock in sizes:
            await conn.execute(
                """
                INSERT INTO product_sizes (product_id, size, stock)
                VALUES ($1, $2, $3)
                """,
                product_id,
                size,
                stock,
            )
        return product_id


