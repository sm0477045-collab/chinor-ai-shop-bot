"""Environment settings and constants loaded from .env."""

import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()

ADMIN_IDS: list[int] = [
    int(item.strip())
    for item in os.getenv("ADMIN_IDS", "").split(",")
    if item.strip().isdigit()
]

AI_DAILY_LIMIT: int = 30
CATALOG_PAGE_SIZE: int = 4
MAX_QUESTION_LENGTH: int = 500
MAX_VOICE_SECONDS: int = 60
