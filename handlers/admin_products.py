"""Admin product management and Add a product form (Section 7.8)."""

import asyncio

import asyncpg
from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from checks import read_number, read_sizes
from config import ADMIN_IDS
from database.products_repo import (
    create_product,
    get_all_products_admin,
    get_categories,
    get_product_admin,
    toggle_product_active,
    update_product_price,
    update_product_sizes,
)
from keyboards import (
    add_product_categories_kb,
    add_product_confirm_kb,
    add_product_gender_kb,
    admin_panel_kb,
    admin_product_manage_kb,
    admin_products_list_kb,
    cancel_kb,
    main_menu_kb,
)
from states import AddProductForm, BroadcastForm, EditProductPriceForm, EditProductSizesForm

router = Router()
router.message.filter(F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))

VALID_GENDERS = {"men", "women", "unisex"}


def _format_sizes_admin(sizes: list[dict]) -> str:
    if not sizes:
        return "none"
    return ", ".join(f"{s['size']} {s['stock']}" for s in sizes)


def _format_admin_product(product: dict) -> str:
    status = "active" if product["is_active"] else "hidden"
    return (
        f"{product['title']} ({status})\n"
        f"Category: {product.get('category', '')}\n"
        f"Gender: {product['gender']}\n"
        f"Color: {product['color']}\n"
        f"Price: {product['price']} somoni\n"
        f"Sizes: {_format_sizes_admin(product.get('sizes', []))}\n"
        f"{product['description']}"
    )


async def ask_next_product_field(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Ask for the first missing field in Add a product form, or show preview card."""
    data = await state.get_data()

    if not data.get("photo_id"):
        await state.set_state(AddProductForm.photo)
        await message.answer("Send a product photo:", reply_markup=cancel_kb())
        return

    if not data.get("title"):
        await state.set_state(AddProductForm.title)
        await message.answer("Product title (up to 60 characters):", reply_markup=cancel_kb())
        return

    if not data.get("category_id"):
        async with pool.acquire() as conn:
            categories = await get_categories(conn)
        await state.set_state(AddProductForm.category)
        await message.answer(
            "Choose a category:",
            reply_markup=add_product_categories_kb(categories),
        )
        return

    if not data.get("gender"):
        await state.set_state(AddProductForm.gender)
        await message.answer("Choose gender:", reply_markup=add_product_gender_kb())
        return

    if not data.get("color"):
        await state.set_state(AddProductForm.color)
        await message.answer("Product color (up to 30 characters):", reply_markup=cancel_kb())
        return

    if not data.get("description"):
        await state.set_state(AddProductForm.description)
        await message.answer("Description (up to 300 characters):", reply_markup=cancel_kb())
        return

    if not data.get("price"):
        await state.set_state(AddProductForm.price)
        await message.answer("Price in somoni (integer > 0):", reply_markup=cancel_kb())
        return

    if not data.get("sizes"):
        await state.set_state(AddProductForm.sizes)
        await message.answer(
            "Sizes and stock in one line, for example: S 3, M 5, L 0",
            reply_markup=cancel_kb(),
        )
        return

    sizes_str = ", ".join(f"{s} {q}" for s, q in data["sizes"])
    preview = (
        f"New product preview:\n"
        f"Title: {data['title']}\n"
        f"Category: {data.get('category_title', data['category_id'])}\n"
        f"Gender: {data['gender']}\n"
        f"Color: {data['color']}\n"
        f"Description: {data['description']}\n"
        f"Price: {data['price']} somoni\n"
        f"Sizes: {sizes_str}"
    )
    await state.set_state(AddProductForm.confirm)
    await message.answer_photo(
        photo=data["photo_id"],
        caption=preview,
        reply_markup=add_product_confirm_kb(),
    )


@router.callback_query(F.data == "adm_products")
async def list_admin_products(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """List all products (active and hidden) for admin editing."""
    async with pool.acquire() as conn:
        products = await get_all_products_admin(conn)

    await callback.answer()
    if callback.message is None:
        return

    if not products:
        await callback.message.answer("No products yet.")
        return

    await callback.message.answer(
        "Choose a product to manage:",
        reply_markup=admin_products_list_kb(products),
    )


@router.callback_query(F.data.startswith("adm_prod:"))
async def open_admin_product(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Show product management card with Price, Sizes, Hide / Show buttons."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    product_id = int(raw_id)
    async with pool.acquire() as conn:
        product = await get_product_admin(conn, product_id)

    if product is None:
        await callback.answer("Product not found.", show_alert=True)
        return

    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            _format_admin_product(product),
            reply_markup=admin_product_manage_kb(product_id, product["is_active"]),
        )


@router.callback_query(F.data.startswith("adm_p_toggle:"))
async def toggle_admin_product(callback: CallbackQuery, pool: asyncpg.Pool) -> None:
    """Hide or show a product (is_active flag)."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    product_id = int(raw_id)
    async with pool.acquire() as conn:
        new_active = await toggle_product_active(conn, product_id)
        product = await get_product_admin(conn, product_id) if new_active is not None else None

    if product is None:
        await callback.answer("Product not found.", show_alert=True)
        return

    await callback.answer("Product shown." if new_active else "Product hidden.")
    if callback.message is not None:
        try:
            await callback.message.edit_text(
                _format_admin_product(product),
                reply_markup=admin_product_manage_kb(product_id, product["is_active"]),
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("adm_p_price:"))
async def start_edit_price(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Start editing product price."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    await state.set_state(EditProductPriceForm.price)
    await state.update_data(edit_product_id=int(raw_id))
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            "Enter new price in somoni (integer > 0):",
            reply_markup=cancel_kb(),
        )


@router.message(EditProductPriceForm.price, F.text)
async def save_edit_price(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Validate and save new product price."""
    price = read_number(message.text or "", 1, 1_000_000)
    if price is None:
        await message.answer("Please enter a positive integer price.")
        return

    data = await state.get_data()
    product_id = data.get("edit_product_id")
    await state.clear()

    async with pool.acquire() as conn:
        updated = await update_product_price(conn, product_id, price)

    if updated:
        await message.answer(
            f"Price updated to {price} somoni.",
            reply_markup=main_menu_kb(),
        )
    else:
        await message.answer("Product not found.", reply_markup=main_menu_kb())


@router.callback_query(F.data.startswith("adm_p_sizes:"))
async def start_edit_sizes(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Start editing product sizes."""
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    await state.set_state(EditProductSizesForm.sizes)
    await state.update_data(edit_product_id=int(raw_id))
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            "Enter sizes in one line, for example: S 3, M 5, L 0",
            reply_markup=cancel_kb(),
        )


@router.message(EditProductSizesForm.sizes, F.text)
async def save_edit_sizes(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Parse and upsert product sizes."""
    sizes = read_sizes(message.text or "")
    if sizes is None:
        await message.answer("Wrong format. Example: S 3, M 5, L 0")
        return

    data = await state.get_data()
    product_id = data.get("edit_product_id")
    await state.clear()

    async with pool.acquire() as conn:
        await update_product_sizes(conn, product_id, sizes)

    summary = ", ".join(f"{s} {q}" for s, q in sizes)
    await message.answer(f"Sizes updated: {summary}", reply_markup=main_menu_kb())


@router.callback_query(F.data == "adm_add_prod")
async def start_add_product(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Start the Add a product form."""
    await state.clear()
    await callback.answer()
    if callback.message is not None:
        await ask_next_product_field(callback.message, state, pool)


@router.message(AddProductForm.photo, F.photo)
async def process_product_photo(
    message: Message,
    bot: Bot,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Feature 7: Save photo and try to auto-fill card fields with AI."""
    import io

    from aiogram.utils.chat_action import ChatActionSender

    from ai.limits import run_ai
    from ai.owner import describe_product_photo

    photo_id = message.photo[-1].file_id
    updates: dict = {"photo_id": photo_id}

    existing = await state.get_data()
    needs_autofill = not any(
        existing.get(k) for k in ("title", "category_id", "gender", "color", "description")
    )

    if needs_autofill and message.from_user is not None:
        buffer = io.BytesIO()
        await bot.download(message.photo[-1], destination=buffer)
        image_bytes = buffer.getvalue()

        async with pool.acquire() as conn:
            categories = await get_categories(conn)

        if categories:
            async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
                result, error = await run_ai(
                    pool,
                    message.from_user.id,
                    "card",
                    describe_product_photo,
                    image_bytes,
                    categories,
                )
            if not error and result is not None:
                title = str(result.get("title") or "").strip()[:60]
                description = str(result.get("description") or "").strip()[:300]
                color = str(result.get("color") or "").strip()[:30]
                gender = str(result.get("gender") or "").strip()
                cat_id = result.get("category_id")
                cat_obj = next((c for c in categories if c["id"] == cat_id), None)

                if title:
                    updates["title"] = title
                if description:
                    updates["description"] = description
                if color:
                    updates["color"] = color
                if gender in VALID_GENDERS:
                    updates["gender"] = gender
                if cat_obj is not None:
                    updates["category_id"] = cat_obj["id"]
                    updates["category_title"] = cat_obj["title"]

                await message.answer(
                    "I filled in the details from the photo. Please enter price and sizes "
                    "(you can edit any field before saving)."
                )

    await state.update_data(**updates)
    await ask_next_product_field(message, state, pool)


@router.message(AddProductForm.title, F.text)
async def process_product_title(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    title = (message.text or "").strip()
    if not title or len(title) > 60:
        await message.answer("Please enter a title up to 60 characters.")
        return
    await state.update_data(title=title)
    await ask_next_product_field(message, state, pool)


@router.callback_query(AddProductForm.category, F.data.startswith("ap_cat:"))
async def process_product_category(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    category_id = int(raw_id)
    async with pool.acquire() as conn:
        categories = await get_categories(conn)
    cat = next((c for c in categories if c["id"] == category_id), None)
    if cat is None:
        await callback.answer("Category not found.", show_alert=True)
        return

    await state.update_data(category_id=cat["id"], category_title=cat["title"])
    await callback.answer()
    if callback.message is not None:
        await ask_next_product_field(callback.message, state, pool)


@router.callback_query(AddProductForm.gender, F.data.startswith("ap_gen:"))
async def process_product_gender(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    gender = callback.data.split(":", 1)[1]
    if gender not in VALID_GENDERS:
        await callback.answer("This button does not work now.")
        return
    await state.update_data(gender=gender)
    await callback.answer()
    if callback.message is not None:
        await ask_next_product_field(callback.message, state, pool)


@router.message(AddProductForm.color, F.text)
async def process_product_color(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    color = (message.text or "").strip()
    if not color or len(color) > 30:
        await message.answer("Please enter a color up to 30 characters.")
        return
    await state.update_data(color=color)
    await ask_next_product_field(message, state, pool)


@router.message(AddProductForm.description, F.text)
async def process_product_description(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    desc = (message.text or "").strip()
    if not desc or len(desc) > 300:
        await message.answer("Please enter a description up to 300 characters.")
        return
    await state.update_data(description=desc)
    await ask_next_product_field(message, state, pool)


@router.message(AddProductForm.price, F.text)
async def process_product_price(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    price = read_number(message.text or "", 1, 1_000_000)
    if price is None:
        await message.answer("Please enter a positive integer price.")
        return
    await state.update_data(price=price)
    await ask_next_product_field(message, state, pool)


@router.message(AddProductForm.sizes, F.text)
async def process_product_sizes(
    message: Message,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    sizes = read_sizes(message.text or "")
    if sizes is None:
        await message.answer("Wrong format. Example: S 3, M 5, L 0")
        return
    await state.update_data(sizes=sizes)
    await ask_next_product_field(message, state, pool)


@router.callback_query(AddProductForm.confirm, F.data.startswith("ap_edit:"))
async def edit_new_product_field(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Clear a single field from the preview and re-ask only that field."""
    field = callback.data.split(":", 1)[1]
    key_map = {
        "photo": {"photo_id": None},
        "title": {"title": None},
        "category": {"category_id": None, "category_title": None},
        "gender": {"gender": None},
        "color": {"color": None},
        "description": {"description": None},
        "price": {"price": None},
        "sizes": {"sizes": None},
    }
    updates = key_map.get(field)
    if not updates:
        await callback.answer("This button does not work now.")
        return

    await state.update_data(**updates)
    await callback.answer()
    if callback.message is not None:
        await ask_next_product_field(callback.message, state, pool)


@router.callback_query(AddProductForm.confirm, F.data == "ap_save")
async def save_new_product(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Insert the new product and its sizes in one transaction."""
    data = await state.get_data()
    sizes = data.get("sizes") or []
    required = ("title", "category_id", "gender", "color", "description", "price")
    if not all(data.get(k) for k in required) or not sizes:
        await callback.answer()
        if callback.message is not None:
            await ask_next_product_field(callback.message, state, pool)
        return

    async with pool.acquire() as conn:
        product_id = await create_product(conn, data, sizes)

    await state.clear()
    await callback.answer("Saved!")
    if callback.message is not None:
        await callback.message.answer(
            f"Product saved with id {product_id}.",
            reply_markup=admin_panel_kb(),
        )


@router.callback_query(F.data == "adm_broadcast")
async def start_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    """Start Message to all broadcast form."""
    from states import BroadcastForm

    await state.set_state(BroadcastForm.text)
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            "Write the message to send to all customers:",
            reply_markup=cancel_kb(),
        )


@router.message(BroadcastForm.text, F.text)
async def send_broadcast_message(
    message: Message,
    bot: Bot,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Send broadcast text to every user with 0.05s delay and ignore blocked chats."""
    from database.users_repo import get_all_user_ids
    from notify import send_safe

    text = (message.text or "").strip()
    if not text:
        await message.answer("Please write a non-empty message.")
        return

    await state.clear()
    async with pool.acquire() as conn:
        user_ids = await get_all_user_ids(conn)

    sent = 0
    for uid in user_ids:
        if await send_safe(bot, uid, text):
            sent += 1
        await asyncio.sleep(0.05)

    await message.answer(
        f"Sent: {sent} of {len(user_ids)}",
        reply_markup=admin_panel_kb(),
    )

