import json

from openai import OpenAIError

from services.classifier import call_llm
from config.settings import ECONOMY_MODEL
from utils.prompt_loader import load_prompt_file

MAX_TURNS = 10
MAX_SUMMARY_CHARS = 1500


def split_history(history: list, max_turns: int = MAX_TURNS) -> tuple[list, list]:
    if max_turns < 1 or len(history) % 2:
        raise ValueError("History must contain complete turns and have a positive turn limit")
    max_messages = max_turns * 2
    return history[:-max_messages], history[-max_messages:]


def compact_context(client_factory, summary, history, budget, logger, *, use_api=True):
    older, recent = split_history(history)
    if not older:
        return summary, recent

    if use_api and budget.remaining:
        messages = [
            {"role": "system", "content": load_prompt_file("summarize.txt")},
            {"role": "user", "content": json.dumps(
                {"existing_summary": summary, "older_messages": older}, ensure_ascii=False
            )},
        ]
        try:
            text, finish_reason = call_llm(
                client_factory(), messages, "summarization", ECONOMY_MODEL, budget, logger,
            )
            text = text.strip()
            if finish_reason == "stop" and 0 < len(text) <= MAX_SUMMARY_CHARS:
                return text, recent
        except OpenAIError:
            pass

    # Keep short customer excerpts when the budget is exhausted or summarization fails.
    excerpts = [summary] if summary else []
    for message in older[::2]:
        text = " ".join(message["content"].split())
        excerpts.append("Customer: " + (text[:237] + "..." if len(text) > 240 else text))
    return "\n".join(excerpts)[-MAX_SUMMARY_CHARS:], recent
