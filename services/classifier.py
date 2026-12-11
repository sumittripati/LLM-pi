import json

from openai import APIConnectionError, OpenAIError

from config.settings import MAX_COMPLETION_TOKENS, STRONG_MODEL, TEMPERATURE
from utils.json_utils import parse_json
from models.schemas import TriageResult
from utils.prompt_loader import load_prompt_file


def call_llm(client, messages, operation, model, budget, logger, *, stream=False):
    budget.consume()
    options = {"stream": True, "stream_options": {"include_usage": True}} if stream else {}
    response = None
    usage = None
    parts = []
    finish_reason = None
    try:
        response = client.chat.completions.create(
            model=model, messages=messages, temperature=TEMPERATURE,
            max_completion_tokens=MAX_COMPLETION_TOKENS, **options,
        )
        if stream:
            with response as chunks:
                for chunk in chunks:
                    if chunk.usage is not None:
                        usage = chunk.usage
                    if chunk.choices:
                        choice = chunk.choices[0]
                        if choice.delta.content:
                            parts.append(choice.delta.content)
                        if choice.finish_reason:
                            finish_reason = choice.finish_reason
        else:
            usage = response.usage
            if response.choices:
                choice = response.choices[0]
                if choice.message.content:
                    parts.append(choice.message.content)
                finish_reason = choice.finish_reason
    finally:
        if response is not None:
            logger.record(operation, model, usage)
    return "".join(parts), finish_reason


def validate_output(raw_text, finish_reason="stop") -> TriageResult:
    if finish_reason != "stop":
        raise ValueError(f"Model response was incomplete ({finish_reason})")
    return TriageResult.model_validate(parse_json(raw_text))


class Classifier:
    def __init__(self, client_factory, *, stream=False, system_prompt=None):
        self.client_factory = client_factory
        self.stream = stream
        self.prompt = system_prompt or load_prompt_file("triage_v1.txt")
        self.repair_prompt = load_prompt_file("repair.txt")

    def classify(self, message, history, summary, model, budget, logger):
        client = self.client_factory()
        messages = [{"role": "system", "content": self.prompt}]
        if summary:
            messages.append({"role": "user", "content": json.dumps(
                {"older_conversation_summary": summary}, ensure_ascii=False
            )})
        messages.extend(history)
        messages.append({"role": "user", "content": message})
        try:
            raw_text, finish_reason = call_llm(
                client, messages, "classification", model, budget, logger, stream=self.stream,
            )
        except APIConnectionError:
            if not budget.remaining:
                raise
            raw_text, finish_reason = call_llm(
                client, messages, "classification", model, budget, logger, stream=self.stream,
            )
        try:
            return validate_output(raw_text, finish_reason), False
        except ValueError as error:
            if not budget.remaining:
                return _fallback(), True
            repair_input = {
                "existing_summary": summary,
                "recent_history": history,
                "customer_message": message,
                "invalid_response": raw_text,
                "validation_error": str(error),
                "required_schema": TriageResult.model_json_schema(),
            }

        repair_messages = [
            {"role": "system", "content": self.repair_prompt},
            {"role": "user", "content": json.dumps(repair_input, ensure_ascii=False)},
        ]
        try:
            raw_text, finish_reason = call_llm(
                client, repair_messages, "repair", STRONG_MODEL, budget, logger, stream=self.stream,
            )
        except OpenAIError:
            return _fallback(), True
        try:
            return validate_output(raw_text, finish_reason), False
        except ValueError:
            return _fallback(), True


def _fallback():
    return TriageResult(
        category="question", urgency="normal",
        entities={"order_id": None, "product": None},
        suggested_reply="Thanks for contacting us. A support agent will review your message.",
        confidence=0.0,
    )
