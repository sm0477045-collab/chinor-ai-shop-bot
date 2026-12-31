"""Reply and inline keyboard builders."""

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)


def main_menu_kb() -> ReplyKeyboardMarkup:
    """Return the main 4x2 reply menu keyboard."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Catalog"), KeyboardButton(text="AI seller")],
            [KeyboardButton(text="Find by photo"), KeyboardButton(text="Pick for my budget")],
            [KeyboardButton(text="Cart"), KeyboardButton(text="My orders")],
            [KeyboardButton(text="Favorites"), KeyboardButton(text="Call a manager")],
        ],
        resize_keyboard=True,
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    """Return a simple Cancel reply keyboard for forms."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Cancel")]],
        resize_keyboard=True,
    )


def categories_kb(categories: list[dict]) -> InlineKeyboardMarkup:
    """Return inline buttons for catalog categories."""
    rows = [
        [InlineKeyboardButton(text=cat["title"], callback_data=f"cat:{cat['id']}:1")]
        for cat in categories
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def category_products_kb(
    category_id: int,
    products: list[dict],
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    """Return inline product buttons, wrapping pagination, and Back button."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=f"{p['title']} - {p['price']} somoni",
                callback_data=f"prod:{p['id']}",
            )
        ]
        for p in products
    ]

    if total_pages > 1:
        prev_page = total_pages if page <= 1 else page - 1
        next_page = 1 if page >= total_pages else page + 1
        rows.append(
            [
                InlineKeyboardButton(text="<", callback_data=f"cat:{category_id}:{prev_page}"),
                InlineKeyboardButton(text=f"{page} of {total_pages}", callback_data="noop"),
                InlineKeyboardButton(text=">", callback_data=f"cat:{category_id}:{next_page}"),
            ]
        )

    rows.append(
        [InlineKeyboardButton(text="Back to categories", callback_data="cat_back")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def product_card_kb(product: dict, is_fav: bool = False) -> InlineKeyboardMarkup:
    """Return size buttons, favorites toggle, pairing, and size helper."""
    size_buttons = [
        InlineKeyboardButton(text=s["size"], callback_data=f"add_size:{s['id']}")
        for s in product.get("sizes", [])
        if s.get("stock", 0) > 0
    ]
    rows: list[list[InlineKeyboardButton]] = []
    if size_buttons:
        rows.append(size_buttons)
    fav_label = "Remove from favorites" if is_fav else "Add to favorites"
    rows.append(
        [InlineKeyboardButton(text=fav_label, callback_data=f"fav_toggle:{product['id']}")]
    )
    extra_row = [
        InlineKeyboardButton(
            text="What goes with it?",
            callback_data=f"goes_with:{product['id']}",
        )
    ]
    if size_buttons:
        extra_row.append(
            InlineKeyboardButton(
                text="Help with size",
                callback_data=f"size_help:{product['id']}",
            )
        )
    rows.append(extra_row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cart_kb(items: list[dict]) -> InlineKeyboardMarkup:
    """Return inline controls for items in the cart."""
    rows: list[list[InlineKeyboardButton]] = []
    for item in items:
        size_id = item["size_id"]
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{item['title']}, {item['size']}",
                    callback_data="noop",
                )
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(text="-", callback_data=f"cart_dec:{size_id}"),
                InlineKeyboardButton(text=str(item["quantity"]), callback_data="noop"),
                InlineKeyboardButton(text="+", callback_data=f"cart_inc:{size_id}"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text="Clear", callback_data="cart_clear"),
            InlineKeyboardButton(text="Checkout", callback_data="checkout_start"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def delivery_days_kb(today) -> InlineKeyboardMarkup:
    """Return 4 delivery day buttons starting from tomorrow."""
    from datetime import timedelta

    buttons = []
    for offset in range(1, 5):
        day = today + timedelta(days=offset)
        buttons.append(
            InlineKeyboardButton(
                text=day.strftime("%d.%m.%Y"),
                callback_data=f"day:{day.isoformat()}",
            )
        )
    return InlineKeyboardMarkup(inline_keyboard=[buttons[:2], buttons[2:]])


def checkout_confirm_kb() -> InlineKeyboardMarkup:
    """Return confirmation keyboard with single-field edit buttons."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Confirm", callback_data="checkout_confirm")],
            [
                InlineKeyboardButton(text="Phone", callback_data="edit_phone"),
                InlineKeyboardButton(text="Address", callback_data="edit_address"),
                InlineKeyboardButton(text="Day", callback_data="edit_day"),
            ],
        ]
    )


QUICK_QUESTIONS = [
    ("q1", "What is new for women?"),
    ("q2", "Do you deliver?"),
    ("q3", "Sneakers under 400"),
]


def ai_seller_menu_kb() -> InlineKeyboardMarkup:
    """Quick starter questions for AI seller plus New chat."""
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"seller_q:{key}")]
        for key, label in QUICK_QUESTIONS
    ]
    rows.append([InlineKeyboardButton(text="New chat", callback_data="seller_new")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def seller_reply_kb(products: list[dict], need_manager: bool) -> InlineKeyboardMarkup:
    """Buttons under AI seller reply: products, order-from-chat, call manager."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=f"{p['title']} - {p['price']} somoni",
                callback_data=f"prod:{p['id']}",
            )
        ]
        for p in products
    ]
    if products:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Make an order from this chat",
                    callback_data="chat_order_start",
                )
            ]
        )
    if need_manager:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Call a manager",
                    callback_data="call_manager",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def products_buttons_kb(products: list[dict]) -> InlineKeyboardMarkup:
    """Return one inline button per product with price from DB."""
    rows = [
        [
            InlineKeyboardButton(
                text=f"{p['title']} - {p['price']} somoni",
                callback_data=f"prod:{p['id']}",
            )
        ]
        for p in products
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def budget_gender_kb() -> InlineKeyboardMarkup:
    """Gender choice for budget outfit picker."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="For men", callback_data="bg:men"),
                InlineKeyboardButton(text="For women", callback_data="bg:women"),
            ]
        ]
    )


def budget_occasion_kb() -> InlineKeyboardMarkup:
    """Occasion choice for budget outfit picker."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Every day", callback_data="bo:Every day"),
                InlineKeyboardButton(text="Work", callback_data="bo:Work"),
            ],
            [
                InlineKeyboardButton(text="Sport", callback_data="bo:Sport"),
                InlineKeyboardButton(text="Party", callback_data="bo:Party"),
            ],
        ]
    )


def budget_result_kb(products: list[dict]) -> InlineKeyboardMarkup:
    """Product buttons plus Another set and Change the budget controls."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=f"{p['title']} - {p['price']} somoni",
                callback_data=f"prod:{p['id']}",
            )
        ]
        for p in products
    ]
    rows.append(
        [
            InlineKeyboardButton(text="Another set", callback_data="budget_another"),
            InlineKeyboardButton(text="Change the budget", callback_data="budget_change"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def chat_order_confirm_kb() -> InlineKeyboardMarkup:
    """Confirm or cancel replacing cart with items parsed from chat."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Yes, go to checkout",
                    callback_data="chat_order_yes",
                ),
                InlineKeyboardButton(
                    text="No",
                    callback_data="chat_order_no",
                ),
            ]
        ]
    )


def back_to_ai_kb() -> InlineKeyboardMarkup:
    """Button letting the customer leave manager chat and return to the AI seller."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Back to the AI seller",
                    callback_data="ticket_back_ai",
                )
            ]
        ]
    )


def ticket_take_kb(ticket_id: int) -> InlineKeyboardMarkup:
    """Admin button to claim an open customer question."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Take",
                    callback_data=f"ticket_take:{ticket_id}",
                )
            ]
        ]
    )


def ticket_admin_kb(ticket_id: int) -> InlineKeyboardMarkup:
    """Buttons for the admin who owns a taken ticket (Reply, Close, AI draft)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Reply",
                    callback_data=f"ticket_reply:{ticket_id}",
                ),
                InlineKeyboardButton(
                    text="Close",
                    callback_data=f"ticket_close:{ticket_id}",
                ),
                InlineKeyboardButton(
                    text="AI draft",
                    callback_data=f"ticket_draft:{ticket_id}",
                ),
            ]
        ]
    )


def admin_order_kb(order_id: int, status: str) -> InlineKeyboardMarkup | None:
    """Return status-transition buttons for admins based on current order status."""
    if status == "new":
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Accepted",
                        callback_data=f"order_status:{order_id}:accepted",
                    ),
                    InlineKeyboardButton(
                        text="Declined",
                        callback_data=f"order_status:{order_id}:declined",
                    ),
                ]
            ]
        )
    if status == "accepted":
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Sent",
                        callback_data=f"order_status:{order_id}:sent",
                    )
                ]
            ]
        )
    if status == "sent":
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Delivered",
                        callback_data=f"order_status:{order_id}:delivered",
                    )
                ]
            ]
        )
    return None


def customer_order_kb(order_id: int, status: str) -> InlineKeyboardMarkup:
    """Buttons under each customer order: History and (if new) Cancel order."""
    buttons = [
        InlineKeyboardButton(
            text="History",
            callback_data=f"order_history:{order_id}",
        )
    ]
    if status == "new":
        buttons.append(
            InlineKeyboardButton(
                text="Cancel order",
                callback_data=f"order_cancel:{order_id}",
            )
        )
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


def admin_panel_kb() -> InlineKeyboardMarkup:
    """Admin panel with the exact 10 buttons from Section 7.8."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="New", callback_data="adm_orders:new"),
                InlineKeyboardButton(text="Accepted", callback_data="adm_orders:accepted"),
                InlineKeyboardButton(text="Sent", callback_data="adm_orders:sent"),
            ],
            [
                InlineKeyboardButton(text="Questions", callback_data="adm_questions"),
                InlineKeyboardButton(
                    text="Customers did not find",
                    callback_data="adm_missed",
                ),
            ],
            [
                InlineKeyboardButton(text="Products", callback_data="adm_products"),
                InlineKeyboardButton(text="Add a product", callback_data="adm_add_prod"),
            ],
            [
                InlineKeyboardButton(text="Numbers", callback_data="adm_numbers"),
                InlineKeyboardButton(text="AI report", callback_data="adm_ai_report"),
            ],
            [
                InlineKeyboardButton(
                    text="Message to all",
                    callback_data="adm_broadcast",
                )
            ],
        ]
    )


def admin_products_list_kb(products: list[dict]) -> InlineKeyboardMarkup:
    """List all products (active and hidden) for admin management."""
    rows = []
    for p in products:
        tag = "" if p["is_active"] else " (hidden)"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{p['title']} - {p['price']} somoni{tag}",
                    callback_data=f"adm_prod:{p['id']}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_product_manage_kb(product_id: int, is_active: bool) -> InlineKeyboardMarkup:
    """Management buttons for a single product inside admin panel."""
    toggle_text = "Hide" if is_active else "Show"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Price", callback_data=f"adm_p_price:{product_id}"),
                InlineKeyboardButton(text="Sizes", callback_data=f"adm_p_sizes:{product_id}"),
                InlineKeyboardButton(text=toggle_text, callback_data=f"adm_p_toggle:{product_id}"),
            ]
        ]
    )


def add_product_categories_kb(categories: list[dict]) -> InlineKeyboardMarkup:
    """Category selector for Add a product form."""
    rows = [
        [InlineKeyboardButton(text=c["title"], callback_data=f"ap_cat:{c['id']}")]
        for c in categories
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def add_product_gender_kb() -> InlineKeyboardMarkup:
    """Gender selector for Add a product form."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="men", callback_data="ap_gen:men"),
                InlineKeyboardButton(text="women", callback_data="ap_gen:women"),
                InlineKeyboardButton(text="unisex", callback_data="ap_gen:unisex"),
            ]
        ]
    )


def add_product_confirm_kb() -> InlineKeyboardMarkup:
    """Save and single-field edit buttons for Add a product preview."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Save", callback_data="ap_save")],
            [
                InlineKeyboardButton(text="Photo", callback_data="ap_edit:photo"),
                InlineKeyboardButton(text="Title", callback_data="ap_edit:title"),
                InlineKeyboardButton(text="Category", callback_data="ap_edit:category"),
            ],
            [
                InlineKeyboardButton(text="Gender", callback_data="ap_edit:gender"),
                InlineKeyboardButton(text="Color", callback_data="ap_edit:color"),
                InlineKeyboardButton(text="Description", callback_data="ap_edit:description"),
            ],
            [
                InlineKeyboardButton(text="Price", callback_data="ap_edit:price"),
                InlineKeyboardButton(text="Sizes", callback_data="ap_edit:sizes"),
            ],
        ]
    )




