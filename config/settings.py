import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
INPUT_RATE = float(os.getenv("INPUT_PRICE_PER_MILLION", "0.15"))
OUTPUT_RATE = float(os.getenv("OUTPUT_PRICE_PER_MILLION", "0.60"))
USD_TO_INR = float(os.getenv("USD_TO_INR", "94"))
MAX_CALLS_PER_RUN=int(os.getenv("MAX_CALLS_PER_RUN"))
TEMPERATURE = 0

ALLOWED_CATEGORIES = {
    "order_status",
    "refund",
    "complaint",
    "question",
    "spam"
}