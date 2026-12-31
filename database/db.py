"""PostgreSQL connection pool and create_tables()."""

import asyncpg

from config import DATABASE_URL


async def create_pool() -> asyncpg.Pool:
    """Create and return an asyncpg connection pool (max 5 connections)."""
    return await asyncpg.create_pool(dsn=DATABASE_URL, min_size=1, max_size=5)


async def create_tables(conn: asyncpg.Connection) -> None:
    """Create all 13 database tables and required indexes if they do not exist."""
    await conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            telegram_id BIGINT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            phone VARCHAR(20),
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS categories (
            id SERIAL PRIMARY KEY,
            title VARCHAR(30) NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS products (
            id SERIAL PRIMARY KEY,
            category_id INT NOT NULL REFERENCES categories(id),
            title VARCHAR(60) NOT NULL,
            description VARCHAR(300) NOT NULL,
            color VARCHAR(30) NOT NULL,
            gender VARCHAR(10) NOT NULL CHECK (gender IN ('men', 'women', 'unisex')),
            price INT NOT NULL CHECK (price > 0),
            photo_id TEXT,
            is_active BOOLEAN NOT NULL DEFAULT TRUE
        );

        CREATE TABLE IF NOT EXISTS product_sizes (
            id SERIAL PRIMARY KEY,
            product_id INT NOT NULL REFERENCES products(id),
            size VARCHAR(10) NOT NULL,
            stock INT NOT NULL CHECK (stock >= 0),
            UNIQUE (product_id, size)
        );

        CREATE TABLE IF NOT EXISTS cart_items (
            user_id BIGINT NOT NULL REFERENCES users(telegram_id),
            size_id INT NOT NULL REFERENCES product_sizes(id),
            quantity INT NOT NULL DEFAULT 1 CHECK (quantity > 0),
            PRIMARY KEY (user_id, size_id)
        );

        CREATE TABLE IF NOT EXISTS orders (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(telegram_id),
            phone VARCHAR(20) NOT NULL,
            address VARCHAR(200) NOT NULL,
            delivery_date DATE NOT NULL,
            status VARCHAR(10) NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'accepted', 'sent', 'delivered', 'declined', 'canceled')),
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS order_items (
            order_id INT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            size_id INT NOT NULL REFERENCES product_sizes(id),
            quantity INT NOT NULL CHECK (quantity > 0),
            price INT NOT NULL CHECK (price > 0),
            PRIMARY KEY (order_id, size_id)
        );

        CREATE TABLE IF NOT EXISTS messages (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(telegram_id),
            role VARCHAR(10) NOT NULL CHECK (role IN ('customer', 'seller', 'manager')),
            text TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS ai_requests (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(telegram_id),
            kind VARCHAR(20) NOT NULL,
            is_ok BOOLEAN NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS favorites (
            user_id BIGINT NOT NULL REFERENCES users(telegram_id),
            product_id INT NOT NULL REFERENCES products(id),
            PRIMARY KEY (user_id, product_id)
        );

        CREATE TABLE IF NOT EXISTS order_history (
            id SERIAL PRIMARY KEY,
            order_id INT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            status VARCHAR(10) NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS tickets (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(telegram_id),
            admin_id BIGINT REFERENCES users(telegram_id),
            status VARCHAR(10) NOT NULL DEFAULT 'open'
                CHECK (status IN ('open', 'taken', 'closed')),
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );

        CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_one_open_per_user
            ON tickets (user_id)
            WHERE status IN ('open', 'taken');

        CREATE TABLE IF NOT EXISTS missed_requests (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(telegram_id),
            text VARCHAR(200) NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );
        """
    )
