"""FSM state groups for all forms."""

from aiogram.fsm.state import State, StatesGroup


class CheckoutForm(StatesGroup):
    phone = State()
    address = State()
    day = State()
    confirm = State()


class BudgetForm(StatesGroup):
    gender = State()
    occasion = State()
    budget = State()


class ChatOrderForm(StatesGroup):
    confirm = State()


class SupportReplyForm(StatesGroup):
    text = State()


class AddProductForm(StatesGroup):
    photo = State()
    title = State()
    category = State()
    gender = State()
    color = State()
    description = State()
    price = State()
    sizes = State()
    confirm = State()


class EditProductPriceForm(StatesGroup):
    price = State()


class EditProductSizesForm(StatesGroup):
    sizes = State()


class BroadcastForm(StatesGroup):
    text = State()


class SizeHelperForm(StatesGroup):
    measurements = State()




