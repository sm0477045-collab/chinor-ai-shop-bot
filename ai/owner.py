"""Owner/admin-facing AI features (7-9)."""

from ai.client import ask_json, ask_json_media

PRODUCT_CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "color": {"type": "string"},
        "category_id": {"type": "integer"},
        "gender": {"type": "string", "enum": ["men", "women", "unisex"]},
    },
    "required": ["title", "description", "color", "category_id", "gender"],
}

DRAFT_REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "draft": {"type": "string"},
    },
    "required": ["draft"],
}

OWNER_REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "tips": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["summary", "tips"],
}


async def describe_product_photo(
    image_bytes: bytes,
    categories: list[dict],
) -> dict | None:
    """Feature 7: Auto-fill product card fields from an admin photo."""
    cat_lines = "\n".join(f"id {c['id']}: {c['title']}" for c in categories)
    rules = (
        "You create catalog cards for Chinor clothing and shoes shop in Dushanbe.\n"
        "Look at the product photo and fill the JSON fields in plain English without Markdown.\n"
        "Rules:\n"
        "- title: short product name (max 60 chars).\n"
        "- description: concise, appealing description (max 300 chars).\n"
        "- color: main color (max 30 chars).\n"
        "- category_id: pick the closest category id strictly from the list below.\n"
        "- gender: one of men, women, unisex.\n\n"
        "Categories:\n"
        f"{cat_lines}"
    )
    return await ask_json_media(
        rules,
        "Create a product card from this photo.",
        image_bytes,
        "image/jpeg",
        PRODUCT_CARD_SCHEMA,
    )


async def draft_manager_reply(messages: list[dict]) -> dict | None:
    """Feature 8: Draft a helpful reply for a human manager."""
    rules = (
        "You assist a human manager at Chinor clothing and shoes shop in Dushanbe.\n"
        "Write one polite, concise reply draft in the same language as the customer's last message.\n"
        "Rules:\n"
        "- Plain text only, no Markdown.\n"
        "- Wherever a decision about money, refunds, discounts, or special terms is needed, "
        "leave the placeholder [...] instead of promising anything.\n"
        "- Keep it to 1 to 3 short sentences."
    )
    chat_lines = [f"{m['role']}: {m['text']}" for m in messages]
    data = "\n".join(chat_lines) if chat_lines else "No previous messages."
    return await ask_json(rules, data, DRAFT_REPLY_SCHEMA)


async def generate_owner_report(stats: dict, missed: list[dict]) -> dict | None:
    """Feature 9: Summarize SQL metrics and give 3 actionable shop tips."""
    rules = (
        "You are a retail advisor for Chinor clothing and shoes shop in Dushanbe.\n"
        "Read the real SQL metrics and the 7-day missed customer searches.\n"
        "Return plain text without Markdown:\n"
        "- summary: 1 to 2 short sentences summarizing current performance.\n"
        "- tips: exactly 3 concrete, actionable recommendations for the owner."
    )
    status_lines = ", ".join(f"{k}: {v}" for k, v in stats.get("orders_by_status", {}).items())
    top_lines = ", ".join(f"{p['title']} ({p['sold']})" for p in stats.get("top_products", []))
    missed_lines = ", ".join(f"{m['query']} ({m['people']})" for m in missed) or "none"
    data = (
        f"Orders by status: {status_lines or 'none'}\n"
        f"Revenue (active + delivered): {stats.get('revenue', 0)} somoni\n"
        f"Top 3 products: {top_lines or 'none'}\n"
        f"AI requests today: {stats.get('ai_today', 0)} (errors: {stats.get('ai_errors_today', 0)})\n"
        f"Customers did not find (7 days): {missed_lines}"
    )
    return await ask_json(rules, data, OWNER_REPORT_SCHEMA)
