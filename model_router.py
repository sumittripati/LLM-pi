import os

from config import settings  # Load project environment settings.

COMPLEX_KEYWORDS = {
    "urgent", "emergency", "smoke", "fire", "electric shock", "danger",
    "aag", "dhua", "refund nahi", "refund bhi", "cancel bhi", "legal",
}


def select_model(customer_message: str, history: list | None = None, summary: str = "") -> str:
    economy = os.getenv("ECONOMY_MODEL", os.getenv("MODEL_NAME", "gpt-4o-mini"))
    strong = os.getenv("STRONG_MODEL", economy)
    text = customer_message.lower()
    if (any(keyword in text for keyword in COMPLEX_KEYWORDS) or len(customer_message) > 250
            or len(history or []) >= 16 or len(summary) > 1000):
        return strong
    return economy
