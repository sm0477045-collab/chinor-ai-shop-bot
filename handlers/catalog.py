"""Catalog pagination, product card, favorites."""

import math

import asyncpg
from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from checks import sizes_text
from config import CATALOG_PAGE_SIZE
from database.cart_repo import add_to_cart
from database.products_repo import (
    count_products_in_category,
    get_categories,
    get_category,
    get_favorites,
    get_page,
    get_product,
    is_favorite,
    toggle_favorite,
)
from database.users_repo import save_user
from keyboards import (
    categories_kb,
    category_products_kb,
    product_card_kb,
    products_buttons_kb,
)

router = Router()


def format_product_card(product: dict) -> str:
    """Build text/caption for a product card."""
    return (
        f"{product['title']}\n"
        f"{product['description']}\n"
        f"Color: {product['color']}\n"
        f"Price: {product['price']} somoni\n"
        f"Sizes: {sizes_text(product)}"
    )


@router.message(F.text == "Catalog")
async def show_categories(message: Message, pool: asyncpg.Pool) -> None:
    """Show all catalog categories as inline buttons."""
    async with pool.acquire() as conn:
        categories = await get_categories(conn)

    if not categories:
        await message.answer("The catalog is empty right now.")
        return

    await message.answer("Choose a category:", reply_markup=categories_kb(categories))


@router.message(F.text == "Favorites")
async def show_favorites(message: Message, pool: asyncpg.Pool) -> None:
    """Show the user's favorite products as inline buttons."""
    user = message.from_user
    if user is None:
        return

    async with pool.acquire() as conn:
        favorites = await get_favorites(conn, user.id)

    if not favorites:
        await message.answer("Your favorites list is empty.")
        return

    await message.answer("Your favorites:", reply_markup=products_buttons_kb(favorites))


@router.callback_query(F.data == "cat_back")
async def back_to_categories(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Return to the categories list by editing the same message."""
    async with pool.acquire() as conn:
        categories = await get_categories(conn)

    if not categories:
        await callback.answer("The catalog is empty.", show_alert=True)
        return

    if callback.message is not None:
        await callback.message.edit_text(
            "Choose a category:",
            reply_markup=categories_kb(categories),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("cat:"))
async def show_category_page(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Edit the message to show a page of products in the selected category."""
    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await callback.answer("This button does not work now.")
        return

    category_id = int(parts[1])
    page = int(parts[2])

    async with pool.acquire() as conn:
        category = await get_category(conn, category_id)
        if not category:
            await callback.answer("Category not found.", show_alert=True)
            return

        total = await count_products_in_category(conn, category_id)
        if total == 0:
            if callback.message is not None:
                await callback.message.edit_text(
                    f"{category['title']}: no products yet.",
                    reply_markup=category_products_kb(category_id, [], 1, 1),
                )
            await callback.answer()
            return

        total_pages = math.ceil(total / CATALOG_PAGE_SIZE)
        if page < 1:
            page = total_pages
        elif page > total_pages:
            page = 1

        products = await get_page(conn, category_id, page, CATALOG_PAGE_SIZE)

    lines = [f"{category['title']}:"]
    for p in products:
        lines.append(f"{p['title']} - {p['price']} somoni")

    if callback.message is not None:
        await callback.message.edit_text(
            "\n".join(lines),
            reply_markup=category_products_kb(category_id, products, page, total_pages),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("prod:"))
async def show_product_card(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Send a product card (photo with caption if photo_id exists, else text)."""
    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("This button does not work now.")
        return

    product_id = int(parts[1])
    async with pool.acquire() as conn:
        product = await get_product(conn, product_id)
        fav = (
            await is_favorite(conn, callback.from_user.id, product_id)
            if product
            else False
        )

    if not product:
        await callback.answer("This product is not available.", show_alert=True)
        return

    text = format_product_card(product)
    kb = product_card_kb(product, is_fav=fav)

    if callback.message is not None:
        if product.get("photo_id"):
            await callback.message.answer_photo(
                photo=product["photo_id"],
                caption=text,
                reply_markup=kb,
            )
        else:
            await callback.message.answer(text, reply_markup=kb)

    await callback.answer()


@router.callback_query(F.data.startswith("fav_toggle:"))
async def toggle_product_favorite(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Add or remove a product from favorites and update the card button."""
    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("This button does not work now.")
        return

    product_id = int(parts[1])
    user = callback.from_user

    async with pool.acquire() as conn:
        await save_user(conn, user.id, user.full_name or user.first_name or "Customer")
        product = await get_product(conn, product_id)
        if not product:
            await callback.answer("This product is not available.", show_alert=True)
            return
        fav = await toggle_favorite(conn, user.id, product_id)

    await callback.answer("Added to favorites." if fav else "Removed from favorites.")
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(
                reply_markup=product_card_kb(product, is_fav=fav)
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("add_size:"))
async def add_size_to_cart(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Add selected size to cart up to available stock."""
    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("This button does not work now.")
        return

    size_id = int(parts[1])
    user = callback.from_user

    async with pool.acquire() as conn:
        await save_user(conn, user.id, user.full_name or user.first_name or "Customer")
        new_qty = await add_to_cart(conn, user.id, size_id)

    if new_qty is None:
        await callback.answer("We do not have more of this size.", show_alert=True)
        return

    await callback.answer(f"Added! In the cart: {new_qty}", show_alert=False)


@router.callback_query(F.data == "noop")
async def noop_callback(callback: CallbackQuery) -> None:
    """Handle inactive buttons such as the page counter."""
    await callback.answer()
