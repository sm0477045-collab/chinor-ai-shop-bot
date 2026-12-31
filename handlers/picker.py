"""Find by photo, budget outfit picker, what goes with it."""

import io

import asyncpg
from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.chat_action import ChatActionSender

from ai.customer import find_by_photo, pick_budget_outfit
from ai.limits import run_ai
from checks import fit_budget, known_products, read_number
from database.chat_repo import add_message, add_missed, get_open_ticket
from database.products_repo import get_all_products
from database.users_repo import save_user
from handlers.support import forward_customer_photo
from keyboards import (
    budget_gender_kb,
    budget_occasion_kb,
    budget_result_kb,
    cancel_kb,
    main_menu_kb,
    products_buttons_kb,
)
from states import BudgetForm, SizeHelperForm

router = Router()

VALID_OCCASIONS = {"Every day", "Work", "Sport", "Party"}


@router.message(F.text == "Find by photo")
async def prompt_photo_search(message: Message) -> None:
    """Explain how to use photo search."""
    await message.answer(
        "Send me a photo of clothing or shoes (you can add a short caption), "
        "and I will find similar items in our shop."
    )


@router.message(StateFilter(None), F.photo)
async def handle_photo_search(message: Message, bot: Bot, pool: asyncpg.Pool) -> None:
    """Find similar catalog products from a customer photo."""
    user = message.from_user
    if user is None or not message.photo:
        return

    caption = (message.caption or "").strip()
    user_name = user.full_name or user.first_name or "Customer"

    async with pool.acquire() as conn:
        await save_user(conn, user.id, user_name)
        ticket = await get_open_ticket(conn, user.id)

    if ticket is not None:
        await forward_customer_photo(message, bot, pool, ticket, user.id, user_name)
        return

    buffer = io.BytesIO()
    await bot.download(message.photo[-1], destination=buffer)
    image_bytes = buffer.getvalue()

    async with pool.acquire() as conn:
        products = await get_all_products(conn)

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            user.id,
            "photo",
            find_by_photo,
            image_bytes,
            products,
            caption,
        )

    if error or result is None:
        await message.answer(error or "The AI is busy now. Try again in a minute or use the Catalog.")
        return

    seen = str(result.get("seen") or "an item").strip()
    matched = known_products(result.get("product_ids"), products)

    customer_note = f"Photo search: {caption}" if caption else "Sent a photo for product search."

    if not matched:
        reply_text = f"I see: {seen}.\nSorry, we do not have anything similar."
        async with pool.acquire() as conn:
            await add_missed(conn, user.id, seen)
            await add_message(conn, user.id, "customer", customer_note)
            await add_message(conn, user.id, "seller", reply_text)
        await message.answer(reply_text)
        return

    item_summary = ", ".join(f"{p['title']} (id {p['id']}, {p['price']} somoni)" for p in matched)
    reply_text = f"I see: {seen}.\nThis is similar:"
    saved_seller_msg = f"I see: {seen}. Similar products: {item_summary}"

    async with pool.acquire() as conn:
        await add_message(conn, user.id, "customer", customer_note)
        await add_message(conn, user.id, "seller", saved_seller_msg)

    await message.answer(reply_text, reply_markup=products_buttons_kb(matched))


async def _run_budget_picker(
    message: Message,
    bot: Bot,
    state: FSMContext,
    pool: asyncpg.Pool,
    user_id: int,
    user_name: str,
    exclude_ids: list[int] | None = None,
) -> None:
    """Filter eligible items in Python, ask AI, post-check with fit_budget, and reply."""
    data = await state.get_data()
    gender = data.get("budget_gender")
    occasion = data.get("budget_occasion")
    budget = data.get("budget_amount")

    if not gender or not occasion or not budget:
        await state.clear()
        await message.answer("Please start again.", reply_markup=main_menu_kb())
        return

    async with pool.acquire() as conn:
        await save_user(conn, user_id, user_name)
        all_products = await get_all_products(conn)

    # Pre-filter in Python: matching gender or unisex, in stock, price <= budget.
    eligible = [
        p
        for p in all_products
        if p["gender"] in (gender, "unisex")
        and p["price"] <= budget
        and any(s.get("stock", 0) > 0 for s in p.get("sizes", []))
    ]

    if not eligible:
        await state.set_state(None)
        await message.answer(
            f"Sorry, we do not have available items under {budget} somoni right now.",
            reply_markup=main_menu_kb(),
        )
        return

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            user_id,
            "budget",
            pick_budget_outfit,
            eligible,
            gender,
            occasion,
            budget,
            exclude_ids,
        )

    if error or result is None:
        await state.set_state(None)
        await message.answer(
            error or "The AI is busy now. Try again in a minute or use the Catalog.",
            reply_markup=main_menu_kb(),
        )
        return

    chosen = fit_budget(result.get("product_ids"), eligible, budget)
    if not chosen:
        await state.set_state(None)
        await message.answer(
            f"Could not build a set within {budget} somoni. Try a higher budget or use the Catalog.",
            reply_markup=main_menu_kb(),
        )
        return

    total = sum(p["price"] for p in chosen)
    advice = str(result.get("advice") or "").strip()
    lines = [f"{p['title']} - {p['price']} somoni" for p in chosen]
    lines.append(f"Total: {total} of {budget} somoni")
    if advice:
        lines.append(advice)

    # Save chosen IDs for "Another set" and end the FSM state while keeping data.
    await state.update_data(budget_last_ids=[p["id"] for p in chosen])
    await state.set_state(None)

    await message.answer(
        "\n".join(lines),
        reply_markup=budget_result_kb(chosen),
    )


@router.message(F.text == "Pick for my budget")
async def start_budget_picker(message: Message, state: FSMContext) -> None:
    """Start the budget outfit picker form."""
    await state.clear()
    await state.set_state(BudgetForm.gender)
    await message.answer("Who is it for?", reply_markup=budget_gender_kb())


@router.callback_query(BudgetForm.gender, F.data.startswith("bg:"))
async def pick_budget_gender(callback: CallbackQuery, state: FSMContext) -> None:
    """Save gender and ask for occasion."""
    gender = callback.data.split(":", 1)[1]
    if gender not in ("men", "women"):
        await callback.answer("This button does not work now.")
        return

    await state.update_data(budget_gender=gender)
    await state.set_state(BudgetForm.occasion)
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer("What for?", reply_markup=budget_occasion_kb())


@router.callback_query(BudgetForm.occasion, F.data.startswith("bo:"))
async def pick_budget_occasion(callback: CallbackQuery, state: FSMContext) -> None:
    """Save occasion and ask for budget."""
    occasion = callback.data.split(":", 1)[1]
    if occasion not in VALID_OCCASIONS:
        await callback.answer("This button does not work now.")
        return

    await state.update_data(budget_occasion=occasion)
    await state.set_state(BudgetForm.budget)
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            "Enter your budget (50 to 20000 somoni):",
            reply_markup=cancel_kb(),
        )


@router.message(BudgetForm.budget, F.text)
async def pick_budget_amount(
    message: Message,
    bot: Bot,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Validate budget amount (50..20000) and generate outfit."""
    amount = read_number(message.text or "", 50, 20000)
    if amount is None:
        await message.answer("Please enter a whole number from 50 to 20000.")
        return

    user = message.from_user
    if user is None:
        return

    await state.update_data(budget_amount=amount, budget_last_ids=[])
    await _run_budget_picker(
        message,
        bot,
        state,
        pool,
        user.id,
        user.full_name or user.first_name or "Customer",
        exclude_ids=None,
    )


@router.callback_query(F.data == "budget_another")
async def cb_budget_another(
    callback: CallbackQuery,
    bot: Bot,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Request another outfit set excluding the previous product IDs."""
    data = await state.get_data()
    if not data.get("budget_gender") or not data.get("budget_amount"):
        await callback.answer("Please start Pick for my budget again.", show_alert=True)
        return

    await callback.answer()
    if callback.message is not None:
        user = callback.from_user
        await _run_budget_picker(
            callback.message,
            bot,
            state,
            pool,
            user.id,
            user.full_name or user.first_name or "Customer",
            exclude_ids=data.get("budget_last_ids") or [],
        )


@router.callback_query(F.data == "budget_change")
async def cb_budget_change(callback: CallbackQuery, state: FSMContext) -> None:
    """Ask only for a new budget amount while keeping gender and occasion."""
    data = await state.get_data()
    if not data.get("budget_gender") or not data.get("budget_occasion"):
        await callback.answer("Please start Pick for my budget again.", show_alert=True)
        return

    await state.set_state(BudgetForm.budget)
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            "Enter your new budget (50 to 20000 somoni):",
            reply_markup=cancel_kb(),
        )


@router.callback_query(F.data.startswith("goes_with:"))
async def cb_what_goes_with_it(
    callback: CallbackQuery,
    bot: Bot,
    pool: asyncpg.Pool,
) -> None:
    """Feature 6: Recommend 1-3 pairing items from other categories."""
    from ai.customer import suggest_pairing
    from database.products_repo import get_product

    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    product_id = int(raw_id)
    async with pool.acquire() as conn:
        product = await get_product(conn, product_id)
        all_products = await get_all_products(conn) if product else []

    if not product:
        await callback.answer("This product is not available.", show_alert=True)
        return

    candidates = [
        p
        for p in all_products
        if p["category_id"] != product["category_id"]
        and any(s.get("stock", 0) > 0 for s in p.get("sizes", []))
    ]
    if not candidates:
        await callback.answer("No matching items in other categories right now.", show_alert=True)
        return

    await callback.answer()
    if callback.message is None:
        return

    async with ChatActionSender.typing(chat_id=callback.message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            callback.from_user.id,
            "goes_with",
            suggest_pairing,
            product,
            candidates,
        )

    if error or result is None:
        await callback.message.answer(
            error or "The AI is busy now. Try again in a minute or use the Catalog."
        )
        return

    picked = known_products(result.get("product_ids"), candidates)[:3]
    if not picked:
        await callback.message.answer("Could not find matching items right now.")
        return

    advice = str(result.get("advice") or "").strip()
    text = f"Goes well with {product['title']}:"
    if advice:
        text = f"{text}\n{advice}"
    await callback.message.answer(text, reply_markup=products_buttons_kb(picked))


@router.callback_query(F.data.startswith("size_help:"))
async def cb_start_size_help(
    callback: CallbackQuery,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Custom AI feature: Start size recommendation for a product."""
    from database.products_repo import get_product
    from states import SizeHelperForm

    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("This button does not work now.")
        return

    product_id = int(raw_id)
    async with pool.acquire() as conn:
        product = await get_product(conn, product_id)

    if not product:
        await callback.answer("This product is not available.", show_alert=True)
        return

    await state.set_state(SizeHelperForm.measurements)
    await state.update_data(size_help_product_id=product_id)
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            f"Size helper for {product['title']}.\n"
            "Write your height and weight (e.g. 175 cm, 72 kg) or foot length in cm:",
            reply_markup=cancel_kb(),
        )


@router.message(SizeHelperForm.measurements, F.text)
async def cb_process_size_help(
    message: Message,
    bot: Bot,
    state: FSMContext,
    pool: asyncpg.Pool,
) -> None:
    """Custom AI feature: Recommend a size strictly from available stock."""
    from ai.customer import recommend_size
    from database.products_repo import get_product

    data = await state.get_data()
    product_id = data.get("size_help_product_id")
    measurements = (message.text or "").strip()
    if not product_id or not measurements:
        await message.answer("Please enter your height/weight or foot length.")
        return

    await state.clear()
    async with pool.acquire() as conn:
        product = await get_product(conn, product_id)

    if not product:
        await message.answer("This product is not available.", reply_markup=main_menu_kb())
        return

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        result, error = await run_ai(
            pool,
            message.from_user.id,
            "size_help",
            recommend_size,
            product,
            measurements,
        )

    if error or result is None:
        await message.answer(
            error or "The AI is busy now. Try again in a minute or use the Catalog.",
            reply_markup=main_menu_kb(),
        )
        return

    available = {s["size"] for s in product.get("sizes", []) if s.get("stock", 0) > 0}
    rec_size = result.get("size")
    reason = str(result.get("reason") or "").strip()

    if isinstance(rec_size, str) and rec_size.strip() in available:
        reply = f"Recommended size for {product['title']}: {rec_size.strip()}"
        if reason:
            reply += f"\n{reason}"
    else:
        reply = reason or "Please choose from the available sizes on the product card."
    await message.answer(reply, reply_markup=main_menu_kb())

