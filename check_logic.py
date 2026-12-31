"""Self-check script for pure-Python functions in checks.py (Level 1 and Level 2)."""

from datetime import date, timedelta

from checks import (
    catalog_text,
    check_order,
    fit_budget,
    is_phone,
    known_products,
    read_day,
    read_number,
    read_sizes,
    sizes_text,
)

PRODUCTS = [
    {
        "id": 1,
        "title": "White sneakers",
        "category": "Shoes",
        "color": "white",
        "gender": "unisex",
        "price": 380,
        "description": "Leather, white sole",
        "sizes": [
            {"id": 11, "size": "40", "stock": 2},
            {"id": 12, "size": "42", "stock": 2},
            {"id": 13, "size": "43", "stock": 0},
        ],
    },
    {
        "id": 2,
        "title": "Black hoodie",
        "category": "Hoodies",
        "color": "black",
        "gender": "unisex",
        "price": 220,
        "description": "Warm cotton hoodie",
        "sizes": [
            {"id": 21, "size": "M", "stock": 3},
            {"id": 22, "size": "L", "stock": 1},
        ],
    },
    {
        "id": 3,
        "title": "Pink T-shirt with flowers",
        "category": "T-shirts",
        "color": "pink",
        "gender": "women",
        "price": 95,
        "description": "Light cotton T-shirt",
        "sizes": [
            {"id": 31, "size": "S", "stock": 4},
            {"id": 32, "size": "M", "stock": 2},
        ],
    },
    {
        "id": 4,
        "title": "Blue office dress",
        "category": "Dresses",
        "color": "blue",
        "gender": "women",
        "price": 340,
        "description": "Classic office dress",
        "sizes": [
            {"id": 41, "size": "S", "stock": 0},
            {"id": 42, "size": "M", "stock": 0},
        ],
    },
    {
        "id": 5,
        "title": "Black wide jeans",
        "category": "Jeans",
        "color": "black",
        "gender": "women",
        "price": 270,
        "description": "Wide-leg denim jeans",
        "sizes": [
            {"id": 51, "size": "S", "stock": 2},
        ],
    },
    {
        "id": 6,
        "title": "White basic T-shirt",
        "category": "T-shirts",
        "color": "white",
        "gender": "unisex",
        "price": 90,
        "description": "Everyday cotton T-shirt",
        "sizes": [
            {"id": 61, "size": "M", "stock": 5},
        ],
    },
]

failed = 0


def check(name: str, condition: bool) -> None:
    global failed
    if condition:
        print(f"OK   - {name}")
    else:
        print(f"BAD  - {name}")
        failed += 1


print("=== Level 1 ===")
check("read_number valid", read_number("600", 50, 20000) == 600)
check("read_number out of range", read_number("20", 50, 20000) is None)
check("read_number text", read_number("abc", 1, 10) is None)

check("is_phone valid", is_phone("901234567") is True)
check("is_phone too short", is_phone("90123456") is False)
check("is_phone letters", is_phone("90123abcd") is False)

today = date(2027, 1, 1)
check("read_day tomorrow", read_day((today + timedelta(days=1)).isoformat(), today) == today + timedelta(days=1))
check("read_day +7 days", read_day((today + timedelta(days=7)).isoformat(), today) == today + timedelta(days=7))
check("read_day today rejected", read_day(today.isoformat(), today) is None)
check("read_day +8 days rejected", read_day((today + timedelta(days=8)).isoformat(), today) is None)
check("read_day invalid format", read_day("02.01.2027", today) is None)

check("sizes_text available", sizes_text(PRODUCTS[0]) == "40, 42")
check("sizes_text sold out", sizes_text(PRODUCTS[3]) == "sold out")

cat = catalog_text(PRODUCTS[:1])
check("catalog_text contains id and price", "id 1: White sneakers" in cat and "380 somoni" in cat)

known = known_products([1, 999, 1, 2, 3, 4, 5, 6], PRODUCTS)
check("known_products filters unknown/dups/max 5", [p["id"] for p in known] == [1, 2, 3, 4, 5])

print("\n=== Level 2 ===")
budget_items = fit_budget([1, 4, 5, 3, 999, 6], PRODUCTS, 600)
check("fit_budget respects budget and skips sold out/expensive", [p["id"] for p in budget_items] == [1, 3, 6])

# check_order: valid + unknown product + case-insensitive size + duplicate aggregation
good, problems = check_order(
    [
        {"product_id": 2, "size": "m", "quantity": 1},
        {"product_id": 2, "size": "M", "quantity": 1},
        {"product_id": 999, "size": "M", "quantity": 1},
        {"product_id": 1, "size": "42", "quantity": None},
    ],
    PRODUCTS,
)
check("check_order aggregates duplicate sizes", len(good) == 2 and good[0]["quantity"] == 2 and good[1]["quantity"] == 1 and not problems)

good2, problems2 = check_order(
    [
        {"product_id": 2, "size": "L", "quantity": 2},
        {"product_id": 1, "size": None, "quantity": 1},
        {"product_id": 1, "size": "45", "quantity": 1},
        {"product_id": 3, "size": "S", "quantity": 0},
    ],
    PRODUCTS,
)
check("check_order reports stock, missing size, wrong size, bad qty", len(good2) == 0 and len(problems2) == 4)

check("read_sizes valid", read_sizes("S 3, m 5, L 0") == [("S", 3), ("M", 5), ("L", 0)])
check("read_sizes invalid", read_sizes("S abc, M 2") is None)

print(f"\nResult: {'ALL OK' if failed == 0 else f'{failed} FAILED'}")
raise SystemExit(failed)
