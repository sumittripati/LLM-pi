import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
INPUT_RATE = float(os.getenv("INPUT_PRICE_PER_MILLION", "0.15"))
OUTPUT_RATE = float(os.getenv("OUTPUT_PRICE_PER_MILLION", "0.60"))
ECONOMY_MODEL = os.getenv("ECONOMY_MODEL", MODEL_NAME)
STRONG_MODEL = os.getenv("STRONG_MODEL", "gpt-4o")
MODEL_PRICES = {
    MODEL_NAME: (INPUT_RATE, OUTPUT_RATE),
    STRONG_MODEL: (
        float(os.getenv("STRONG_INPUT_PRICE", "2.50")),
        float(os.getenv("STRONG_OUTPUT_PRICE", "10.00")),
    ),
    ECONOMY_MODEL: (
        float(os.getenv("ECONOMY_INPUT_PRICE", str(INPUT_RATE))),
        float(os.getenv("ECONOMY_OUTPUT_PRICE", str(OUTPUT_RATE))),
    ),
}
USD_TO_INR = float(os.getenv("USD_TO_INR", "85"))
MAX_CALLS_PER_RUN = int(os.getenv("MAX_CALLS_PER_RUN", "2"))
MAX_COMPLETION_TOKENS = int(os.getenv("MAX_COMPLETION_TOKENS", "350"))
TEMPERATURE = 0

ALLOWED_CATEGORIES = {"order_status", "refund", "complaint", "question", "spam"}
