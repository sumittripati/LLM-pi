import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")

TEMPERATURE = 0

ALLOWED_CATEGORIES = {
    "order_status",
    "refund",
    "complaint",
    "question",
    "spam"
}