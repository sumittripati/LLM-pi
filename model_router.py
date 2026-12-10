import re

from config.settings import ECONOMY_MODEL, STRONG_MODEL

COMPLEX_KEYWORDS = {
    "urgent", "emergency", "smoke", "fire", "electric shock", "danger",
    "aag", "dhua", "refund nahi", "refund bhi", "cancel bhi", "legal",
}
COMPLEX_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(word) for word in sorted(COMPLEX_KEYWORDS)) + r")\b",
    re.IGNORECASE,
)


def select_model(customer_message: str, history=None, summary="") -> str:
    if (COMPLEX_PATTERN.search(customer_message) or len(customer_message) > 250
            or len(history or []) >= 16 or len(summary) > 1000):
        return STRONG_MODEL
    return ECONOMY_MODEL
