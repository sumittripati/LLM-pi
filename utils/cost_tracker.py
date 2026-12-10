import csv
from utils.json_store import locked
from dataclasses import dataclass
from pathlib import Path

from config.settings import BASE_DIR, MODEL_NAME, MODEL_PRICES, USD_TO_INR

HEADER = ("operation", "model", "input_tokens", "output_tokens", "cost_usd", "cost_inr")
LEGACY_HEADER = ("operation", "input_tokens", "output_tokens", "cost_inr")


def calculate_cost(input_tokens, output_tokens, model=MODEL_NAME):
    return _cost_usd(input_tokens, output_tokens, model) * USD_TO_INR


def _cost_usd(input_tokens, output_tokens, model):
    input_rate, output_rate = MODEL_PRICES[model]
    return (input_tokens * input_rate + output_tokens * output_rate) / 1_000_000


@dataclass(frozen=True)
class CostEntry:
    operation: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None

    @property
    def cost_inr(self):
        if self.cost_usd is not None:
            return self.cost_usd * USD_TO_INR
        return None


class CostLogger:
    def __init__(self, path=BASE_DIR / "data" / "costs.csv"):
        self.path = Path(path) if path is not None else None
        self.entries = []

    def record(self, operation, model, usage):
        input_tokens = usage.prompt_tokens if usage is not None else None
        output_tokens = usage.completion_tokens if usage is not None else None
        cost = None if usage is None else _cost_usd(input_tokens, output_tokens, model)
        entry = CostEntry(operation, model, input_tokens, output_tokens, cost)
        self.entries.append(entry)
        if self.path is not None:
            with locked(self.path):
                self._append(entry)
        return entry.cost_inr

    def _append(self, entry):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a+", newline="", encoding="utf-8") as file:
            file.seek(0)
            header = tuple(next(csv.reader(file), ()))
            writer = csv.writer(file)
            file.seek(0, 2)
            if not header:
                writer.writerow(HEADER)
                header = HEADER
            inr = None if entry.cost_inr is None else round(entry.cost_inr, 10)
            if header == LEGACY_HEADER:
                writer.writerow((entry.operation, entry.input_tokens, entry.output_tokens, inr))
            elif header == HEADER:
                usd = None if entry.cost_usd is None else round(entry.cost_usd, 10)
                writer.writerow((entry.operation, entry.model, entry.input_tokens,
                                 entry.output_tokens, usd, inr))
            else:
                raise ValueError(f"Unrecognized CSV header in {self.path}")

    @property
    def total_usd(self):
        return sum(entry.cost_usd or 0 for entry in self.entries)


def log_usage(operation, usage):
    return CostLogger().record(operation, MODEL_NAME, usage)


def record_usage(operation, response):
    return log_usage(operation, response.usage)
