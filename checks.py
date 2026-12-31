"""Pure Python validation and business logic checks (no Telegram, DB, or AI)."""

from datetime import date, timedelta


def read_number(text: str, low: int, high: int) -> int | None:
    """Parse an integer within [low, high] inclusive, or return None."""
    clean = (text or "").strip()
    if not clean or not clean.isdigit() or not clean.isascii():
        return None
    value = int(clean)
    return value if low <= value <= high else None


def is_phone(text: str) -> bool:
    """Return True if text consists of exactly 9 ASCII digits."""
    clean = (text or "").strip()
    return len(clean) == 9 and clean.isdigit() and clean.isascii()


def read_day(text: str, today: date) -> date | None:
    """Parse YYYY-MM-DD if it is from tomorrow up to 7 days ahead inclusive."""
    if not text or not isinstance(text, str):
        return None
    try:
        parsed = date.fromisoformat(text.strip())
    except ValueError:
        return None

    min_day = today + timedelta(days=1)
    max_day = today + timedelta(days=7)
    if min_day <= parsed <= max_day:
        return parsed
    return None


def sizes_text(product: dict) -> str:
    """Return available sizes as 'M, L' or 'sold out' if none have stock."""
    available = [s["size"] for s in product.get("sizes", []) if s.get("stock", 0) > 0]
    return ", ".join(available) if available else "sold out"


def catalog_text(products: list[dict]) -> str:
    """Format active products one per line for the AI system instruction."""
    lines = []
    for p in products:
        lines.append(
            f"id {p['id']}: {p['title']} | {p.get('category', '')} | {p['color']} | "
            f"{p['gender']} | {p['price']} somoni | sizes: {sizes_text(p)} | {p['description']}"
        )
    return "\n".join(lines)


def known_products(ids: list | None, products: list[dict]) -> list[dict]:
    """Return up to 5 unique known products matching the given IDs."""
    if not ids or not isinstance(ids, list):
        return []
    by_id = {p["id"]: p for p in products}
    result: list[dict] = []
    seen: set[int] = set()
    for raw_id in ids:
        if not isinstance(raw_id, int) or isinstance(raw_id, bool):
            continue
        if raw_id in by_id and raw_id not in seen:
            seen.add(raw_id)
            result.append(by_id[raw_id])
            if len(result) >= 5:
                break
    return result


def fit_budget(ids: list | None, products: list[dict], budget: int) -> list[dict]:
    """Select products in order while total price stays within budget.

    Unknown, duplicate, sold-out, or too-expensive items are skipped and iteration continues.
    """
    if not ids or not isinstance(ids, list) or budget <= 0:
        return []
    by_id = {p["id"]: p for p in products}
    selected: list[dict] = []
    seen: set[int] = set()
    total = 0

    for raw_id in ids:
        if not isinstance(raw_id, int) or isinstance(raw_id, bool):
            continue
        if raw_id in seen or raw_id not in by_id:
            continue
        product = by_id[raw_id]
        has_stock = any(s.get("stock", 0) > 0 for s in product.get("sizes", []))
        if not has_stock:
            continue
        price = product["price"]
        if total + price > budget:
            continue
        seen.add(raw_id)
        selected.append(product)
        total += price

    return selected


def check_order(items: list | None, products: list[dict]) -> tuple[list[dict], list[str]]:
    """Validate AI-extracted order items against catalog stock.

    Returns (good, problems) where each good item has:
    size_id, title, size, price, quantity.
    """
    if not items or not isinstance(items, list):
        return [], []

    by_id = {p["id"]: p for p in products}
    aggregated: dict[int, dict] = {}
    problems: list[str] = []

    for entry in items:
        if not isinstance(entry, dict):
            continue
        product_id = entry.get("product_id")
        if not isinstance(product_id, int) or isinstance(product_id, bool):
            continue
        product = by_id.get(product_id)
        if product is None:
            continue

        title = product["title"]
        raw_qty = entry.get("quantity")
        if raw_qty is None:
            quantity = 1
        elif not isinstance(raw_qty, int) or isinstance(raw_qty, bool) or raw_qty <= 0:
            problems.append(f"{title}: invalid quantity.")
            continue
        else:
            quantity = raw_qty

        available_sizes = [
            s["size"] for s in product.get("sizes", []) if s.get("stock", 0) > 0
        ]
        raw_size = entry.get("size")
        norm_size = str(raw_size).strip().upper() if isinstance(raw_size, str) else ""

        if not norm_size:
            if available_sizes:
                problems.append(
                    f"{title}: please choose a size. We have {', '.join(available_sizes)}."
                )
            else:
                problems.append(f"{title}: sold out.")
            continue

        size_row = next(
            (
                s
                for s in product.get("sizes", [])
                if s.get("size", "").strip().upper() == norm_size
            ),
            None,
        )
        if size_row is None or size_row.get("stock", 0) <= 0:
            if available_sizes:
                problems.append(
                    f"{title}: no size {str(raw_size).strip()}. "
                    f"We have {', '.join(available_sizes)}."
                )
            else:
                problems.append(f"{title}: sold out.")
            continue

        size_id = size_row["id"]
        if size_id in aggregated:
            aggregated[size_id]["quantity"] += quantity
        else:
            aggregated[size_id] = {
                "size_id": size_id,
                "title": title,
                "size": size_row["size"],
                "price": product["price"],
                "quantity": quantity,
                "stock": size_row["stock"],
            }

    good: list[dict] = []
    for item in aggregated.values():
        stock = item.pop("stock")
        if item["quantity"] > stock:
            problems.append(f"{item['title']}, {item['size']}: only {stock} left.")
        else:
            good.append(item)

    return good, problems


def read_sizes(text: str) -> list[tuple[str, int]] | None:
    """Parse 'S 3, m 5, L 0' into [('S', 3), ('M', 5), ('L', 0)], or None on error."""
    if not text or not isinstance(text, str):
        return None
    parts = [part.strip() for part in text.split(",")]
    if not parts or any(not p for p in parts):
        return None

    result: list[tuple[str, int]] = []
    seen: set[str] = set()
    for part in parts:
        tokens = part.split()
        if len(tokens) != 2:
            return None
        size = tokens[0].strip().upper()
        stock_str = tokens[1].strip()
        if not size or len(size) > 10 or not stock_str.isdigit() or not stock_str.isascii():
            return None
        if size in seen:
            return None
        seen.add(size)
        result.append((size, int(stock_str)))
    return result


