"""Common handlers: /start, /help, Cancel (always registered first)."""

import asyncpg
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from database.users_repo import save_user
from keyboards import main_menu_kb

router = Router()

COMING_SOON_BUTTONS: set[str] = set()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, pool: asyncpg.Pool) -> None:
    """Save user and show main menu without registration."""
    await state.clear()
    user = message.from_user
    if user is not None:
        name = user.full_name or user.first_name or "Customer"
        async with pool.acquire() as conn:
            await save_user(conn, user.id, name)

    await message.answer(
        "Welcome to Chinor shop!\n"
        "Choose a button below or just ask our AI seller what you are looking for.",
        reply_markup=main_menu_kb(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Show short help text."""
    await message.answer(
        "How to use the Chinor bot:\n"
        "- Catalog: browse products by category and choose a size.\n"
        "- AI seller: ask about clothes, shoes, sizes, or delivery in your language.\n"
        "- Cart: view or change items before ordering.\n"
        "- My orders: check your recent orders.\n"
        "- Cancel: stop any current form and return to the menu.",
        reply_markup=main_menu_kb(),
    )


@router.message(Command("cancel"))
@router.message(F.text == "Cancel")
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    """Cancel any active form and return to main menu."""
    await state.clear()
    await message.answer("Canceled. Choose an option from the menu.", reply_markup=main_menu_kb())
