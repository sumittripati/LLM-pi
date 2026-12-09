import os
from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")

TEMPERATURE = 0

ALLOWED_CATEGORIES = {
    "order_status",
    "refund",
    "complaint",
    "question",
    "spam"
}