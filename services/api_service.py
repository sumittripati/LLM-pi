import time
from pathlib import Path

from api_schemas import ClassifyResponse
from config.settings import BASE_DIR
from services.classifier import Classifier
from storage.cache import ResponseCache
from storage.conversation import ConversationManager
from triage import Triage
from utils.cost_tracker import CostLogger


def classify_for_api(client, message, customer_id=None, *, directory=None, cache_enabled=None):
    start = time.perf_counter()
    root = Path(directory or BASE_DIR / "data")
    logger = CostLogger(root / "costs.csv")
    service = Triage(Classifier(lambda: client), ConversationManager(root / "conversations.json"),
                     ResponseCache(root / "cache.json", enabled=cache_enabled), logger)
    processed = service.process(customer_id, message)
    entries = logger.entries
    known = all(entry.cost_inr is not None for entry in entries)
    inputs = sum(entry.input_tokens or 0 for entry in entries)
    outputs = sum(entry.output_tokens or 0 for entry in entries)
    return ClassifyResponse(**processed.result.model_dump(),
                            model_name=entries[0].model if entries else "cache",
                            cost_inr=sum(entry.cost_inr for entry in entries) if known else None,
                            input_tokens=inputs, output_tokens=outputs, total_tokens=inputs + outputs,
                            cache_hit=processed.cached, needs_review=processed.needs_review,
                            usage_complete=known, latency_seconds=time.perf_counter() - start)
