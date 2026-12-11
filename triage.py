import argparse
import sqlite3
import sys
from dataclasses import dataclass

from openai import OpenAIError

from storage.cache import ResponseCache, generate_cache_key
from services.classifier import Classifier
from config.openai_client import create_client
from config.settings import BASE_DIR, MAX_CALLS_PER_RUN
from services.context_manager import compact_context
from storage.conversation import Conversation, ConversationManager
from services.model_router import select_model
from models.schemas import TriageResult
from utils.call_budget import CallBudget
from utils.cost_tracker import CostLogger
from utils.validators import validate_message


@dataclass(frozen=True)
class ProcessedMessage:
    result: TriageResult
    cached: bool
    needs_review: bool
    api_calls: int


class Triage:
    def __init__(self, classifier, conversations, cache, logger, max_calls=MAX_CALLS_PER_RUN):
        self.classifier = classifier
        self.conversations = conversations
        self.cache = cache
        self.logger = logger
        self.max_calls = max_calls

    def _key(self, customer_id, message, state, model):
        return generate_cache_key(
            customer_id, message, state.history, state.summary, model,
            self.classifier.prompt, self.classifier.repair_prompt,
        )

    def process(self, customer_id, message, *, replay=True):
        message = validate_message(message)
        if customer_id is not None:
            customer_id = customer_id.strip()
            if not customer_id:
                raise ValueError("Customer ID cannot be empty")
        state = self.conversations.get(customer_id) if customer_id is not None else Conversation()
        budget = CallBudget(self.max_calls)
        state.summary, state.history = compact_context(
            self.classifier.client_factory, state.summary, state.history, budget, self.logger,
            use_api=False,
        )
        model = select_model(message, state.history, state.summary)
        key = self._key(customer_id, message, state, model)
        cached = self.cache.get(key) if replay else None
        if cached is not None:
            return ProcessedMessage(cached, True, False, 0)

        result, needs_review = self.classifier.classify(
            message, state.history, state.summary, model, budget, self.logger,
        )
        if customer_id is not None:
            state.history.extend([
                {"role": "user", "content": message},
                {"role": "assistant", "content": (
                    "Message queued for human review." if needs_review or result.category == "spam"
                    else result.suggested_reply
                )},
            ])
            state.summary, state.history = compact_context(
                self.classifier.client_factory, state.summary, state.history, budget, self.logger,
            )
            self.conversations.save(customer_id, state)
            # Allow a retry of the latest customer message without adding a duplicate turn.
            model = select_model(message, state.history, state.summary)
            key = self._key(customer_id, message, state, model)

        if not needs_review:
            self.cache.set(key, result, customer_id)
        return ProcessedMessage(result, False, needs_review, budget.calls)


def print_result(processed, stream):
    result = processed.result
    if stream and result.category != "spam":
        print("Suggested reply", file=sys.stderr)
        words = result.suggested_reply.split(" ")
        for index, word in enumerate(words):
            ending = " " if index < len(words) - 1 else "\n"
            print(word, end=ending, file=sys.stderr, flush=True)
    print(result.model_dump_json(indent=2))
    if processed.needs_review:
        print("Model output could not be validated. Route this message for human review.",
              file=sys.stderr)
    elif result.category == "spam":
        print("Spam flagged. Skip the suggested reply.", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Classify customer messages as validated JSON.")
    parser.add_argument("--customer", help="Customer ID for persisted conversation history")
    parser.add_argument("--message", help="Process one message and exit")
    parser.add_argument("--no-cache", action="store_true", help="Disable cache reads and writes")
    parser.add_argument("--new-turn", action="store_true", help="Treat an identical message as a new turn")
    parser.add_argument("--no-stream", action="store_true", help="Print only the completed JSON result")
    args = parser.parse_args(argv)
    interactive = args.message is None
    customer = args.customer
    api_client = None

    def get_client():
        nonlocal api_client
        if api_client is None:
            api_client = create_client()
        return api_client

    try:
        triage = Triage(
            Classifier(get_client, stream=not args.no_stream),
            ConversationManager(),
            ResponseCache(enabled=False if args.no_cache else None),
            CostLogger(BASE_DIR / "data" / "costs.csv"),
        )
        if interactive and customer is None:
            print("Customer ID (blank for stateless mode): ", end="", file=sys.stderr, flush=True)
            customer = input().strip() or None
        while True:
            try:
                if interactive:
                    print("Customer message (blank to exit): ", end="", file=sys.stderr, flush=True)
                    message = input()
                    if not message.strip():
                        return 0
                else:
                    message = args.message
                print_result(triage.process(customer, message, replay=not args.new_turn),
                             stream=not args.no_stream)
            except (OpenAIError, ValueError, OSError, sqlite3.Error) as error:
                if isinstance(error, OpenAIError):
                    print(f"OpenAI request failed ({type(error).__name__}).", file=sys.stderr)
                else:
                    print(f"Triage error: {error}", file=sys.stderr)
                if not interactive:
                    return 1
            if not interactive:
                return 0
    except (EOFError, KeyboardInterrupt):
        return 0
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"Triage setup error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
