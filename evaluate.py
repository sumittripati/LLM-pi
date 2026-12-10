"""Run the same 100 messages with a cold cache and with caching disabled."""

import argparse
import json
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from shutil import rmtree
from types import SimpleNamespace as NS
from uuid import uuid4

from storage.cache import ResponseCache
from services.classifier import Classifier
from config.openai_client import create_client
from config.settings import BASE_DIR, USD_TO_INR
from storage.conversation import ConversationManager
from models.schemas import TriageResult
from triage import Triage
from utils.cost_tracker import CostLogger


def workload():
    templates = (
        "Where is order {order}?",
        "Please refund the headphones in order {order}.",
        "Order {order} arrived damaged.",
        "Do you sell a case for the headphones from order {order}?",
        "Urgent: the kettle in order {order} is smoking.",
        "Order {order} abhi tak nahi mila. Delivery kab hogi?",
    )
    first = [(None, templates[i % len(templates)].format(order=4400 + i)) for i in range(48)]
    followups = [("customer-a", "Where is order 4471?")]
    followups.extend(("customer-a", f"Could it arrive by day {day}?") for day in range(1, 12))
    return first + first[:40] + followups


class FixtureClient:
    """Scripted SDK responses with deterministic token counts and validation faults."""

    def __init__(self):
        self.chat = NS(completions=NS(create=self.create))

    def create(self, *, model, messages, stream=False, **options):
        last = messages[-1]["content"]
        usage = NS(prompt_tokens=500 + sum(len(m["content"]) for m in messages[1:]) // 4,
                   completion_tokens=75)
        finish_reason = "stop"
        if "summarization assistant" in messages[0]["content"]:
            text = "Customer asked about order 4471. Delivery timing is unresolved."
            usage.completion_tokens = 20
        else:
            repairing = "JSON repair assistant" in messages[0]["content"]
            current = json.loads(last)["customer_message"] if repairing else last
            order = next((word.rstrip("?.") for word in current.split()
                          if word.rstrip("?.").isdigit() and len(word.rstrip("?.")) == 4), None)
            if "Could it arrive" in current:
                assert any("4471" in m["content"] for m in messages[1:-1]), "History was lost"
                order = "4471"
            text = json.dumps({
                "category": "order_status", "urgency": "normal",
                "entities": {"order_id": order, "product": None},
                "suggested_reply": "Thanks. Could you share the tracking status?",
                "confidence": 0.9,
            })
            if order == "4400" and not repairing:
                text = "```JSON\n" + text + "\n```"
            elif order == "4401" and not repairing:
                text = "{broken"
            elif order == "4402":
                text = '{"category": "unknown"}'
            elif order == "4403" and not repairing:
                finish_reason = "length"
            elif order == "4404" and not repairing:
                text = None
        if stream:
            return FixtureStream(text, usage, finish_reason)
        choices = [] if text is None else [NS(message=NS(content=text), finish_reason=finish_reason)]
        return NS(choices=choices, usage=usage)


class FixtureStream:
    def __init__(self, text, usage, finish_reason):
        self.text = text
        self.usage = usage
        self.finish_reason = finish_reason

    def __enter__(self):
        if self.text is not None:
            for offset in range(0, len(self.text), 23):
                yield NS(choices=[NS(delta=NS(content=self.text[offset:offset + 23]),
                                      finish_reason=None)], usage=None)
            yield NS(choices=[NS(delta=NS(content=None), finish_reason=self.finish_reason)],
                     usage=None)
        yield NS(choices=[], usage=self.usage)

    def __exit__(self, *exc):
        return False


@contextmanager
def evaluation_directory():
    parent = (BASE_DIR / "data").resolve()
    parent.mkdir(parents=True, exist_ok=True)
    root = parent / f"evaluation-{uuid4().hex}"
    root.mkdir()
    try:
        yield root
    finally:
        if root.resolve().parent == parent:
            rmtree(root)


def run(messages, root, factory, *, cache_enabled, live):
    logger = CostLogger(root / "costs.csv")
    cache = ResponseCache(root / "cache.json", enabled=cache_enabled)
    conversations = ConversationManager(root / "conversations.json")
    triage = Triage(Classifier(factory, stream=True), conversations, cache, logger, max_calls=2)
    failures = []
    results = []
    for position, (customer, message) in enumerate(messages, start=1):
        previous_entries = len(logger.entries)
        try:
            processed = triage.process(customer, message)
            TriageResult.model_validate_json(processed.result.model_dump_json())
            if processed.cached:
                assert processed.api_calls == 0 and len(logger.entries) == previous_entries
            results.append(processed)
        except Exception as error:
            failures.append({"message_number": position, "exception": type(error).__name__})
            if live and not results:
                break

    conversation = conversations.get("customer-a")
    totals = {
        "attempted": len(results) + len(failures),
        "processed": len(results),
        "crashes": len(failures),
        "failures": failures,
        "fallbacks": sum(result.needs_review for result in results),
        "cache_hits": cache.hits,
        "cache_misses": cache.misses,
        "cache_hit_rate_percent": round(100 * cache.hits / max(cache.hits + cache.misses, 1), 2),
        "calls_by_operation": dict(Counter(entry.operation for entry in logger.entries)),
        "calls_by_model": dict(Counter(entry.model for entry in logger.entries)),
        "calls_missing_usage": sum(entry.cost_usd is None for entry in logger.entries),
        "cost_usd": round(logger.total_usd, 10),
        "cost_inr": round(logger.total_usd * USD_TO_INR, 10),
        "conversation_turns_retained": len(conversation.history) // 2,
        "rolling_summary_saved": bool(conversation.summary),
    }
    return totals, results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Run the two passes on the OpenAI API")
    parser.add_argument("--output", type=Path, help="Save the JSON report to this file")
    args = parser.parse_args(argv)
    with evaluation_directory() as root:
        if args.live:
            client = create_client()
        else:
            client = FixtureClient()
        messages = workload()
        cached, cached_results = run(messages, root / "cached", lambda: client,
                                     cache_enabled=True, live=args.live)
        uncached, uncached_results = run(messages, root / "uncached", lambda: client,
                                         cache_enabled=False, live=args.live)

    complete = cached["processed"] == uncached["processed"] == len(messages)
    baseline = uncached["cost_usd"]
    savings = None
    if complete and baseline and not (cached["calls_missing_usage"] or uncached["calls_missing_usage"]):
        savings = round(100 * (baseline - cached["cost_usd"]) / baseline, 2)

    report = {
        "mode": "live_openai_usage_at_configured_rates" if args.live else "fixture_simulated_usage",
        "messages_per_pass": len(messages),
        "usd_to_inr": USD_TO_INR,
        "with_cache": cached,
        "without_cache": uncached,
        "cost_saving_percent": savings,
    }
    rendered = json.dumps(report, indent=2) + "\n"
    print(rendered, end="")
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")

    if not args.live and complete:
        assert [item.result for item in cached_results] == [item.result for item in uncached_results]
        assert len(messages) == 100 and cached["cache_hits"] == 39
        assert cached["fallbacks"] == uncached["fallbacks"] == 2
        assert cached["conversation_turns_retained"] == 10 and cached["rolling_summary_saved"]
        assert cached["calls_by_operation"] == {"classification": 61, "repair": 5, "summarization": 2}
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
