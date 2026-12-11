
import os
import json
import time
import asyncio
import logging
import hashlib

from pathlib import Path

from openai import AsyncOpenAI, OpenAIError

from services.async_classification import (
    classify_message
)


from storage.cache import ResponseCache, generate_cache_key
from services.model_router import select_model
from utils.prompt_loader import load_prompt_file
from models.schemas import TriageResult
from utils.cost_tracker import CostLogger
from api_schemas import ClassifyResponse

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[1]

PROMPT_PATH = (
    BASE_DIR / "prompts" / "stream_reply.txt"
)


def encode_event(event_type, **data):

    event = {
        "type": event_type,
        **data
    }

    return json.dumps(
        event,
        ensure_ascii=False
    ) + "\n"


async def stream_classification(
    client: AsyncOpenAI,
    message: str,
    semaphore: asyncio.Semaphore,
    customer_id: str | None = None
):

    start = time.perf_counter()

    try:

        cache = None
        cached = None
        if customer_id is None:
            prompt = load_prompt_file("stream_reply.txt")
            base_key = generate_cache_key(None, message, [], "", select_model(message),
                                          load_prompt_file("triage_v1.txt"), load_prompt_file("repair.txt"))
            key = hashlib.sha256((base_key + prompt).encode()).hexdigest()
            cache = await asyncio.to_thread(ResponseCache)
            cached = await asyncio.to_thread(cache.get, key)
        if cached is None:
            result = await classify_message(client=client, message=message, semaphore=semaphore,
                                            customer_id=customer_id)
        else:
            result = ClassifyResponse(**cached.model_dump(), cost_inr=0, latency_seconds=time.perf_counter()-start,
                                      input_tokens=0, output_tokens=0, total_tokens=0, model_name="cache",
                                      cache_hit=True)

        yield encode_event(
            "classification",
            category=result.category,
            urgency=result.urgency,
            entities=result.entities.model_dump(),
            confidence=result.confidence
        )

        if result.cache_hit or customer_id is not None or result.needs_review or result.category == "spam":
            yield encode_event("delta", text=result.suggested_reply)
            yield encode_event("done", result=result.model_dump())
            return

        # Stage 2: Stream suggested reply

        payload = {
            "customer_message": message,
            "classification": result.model_dump(
                exclude={
                    "cost_inr",
                    "latency_seconds",
                    "model_name",
                    "input_tokens",
                    "output_tokens",
                    "total_tokens",
                    "cache_hit",
                    "usage_complete"
                }
            )
        }

        messages = [
            {
                "role": "system",
                "content": prompt
            },
            {
                "role": "user",
                "content": json.dumps(
                    payload,
                    ensure_ascii=False
                )
            }
        ]

        usage = None

        reply_parts = []

        finish_reason = None

        received_usage = False

        async with semaphore:

            stream = await client.chat.completions.create(
                model=result.model_name,
                messages=messages,
                temperature=0,
                max_completion_tokens=int(
                    os.getenv(
                        "MAX_COMPLETION_TOKENS",
                        "350"
                    )
                ),
                stream=True,
                stream_options={
                    "include_usage": True
                }
            )

            try:

                async for chunk in stream:

                    if chunk.usage is not None:

                        usage = chunk.usage

                        received_usage = True

                    if not chunk.choices:

                        continue

                    choice = chunk.choices[0]

                    if choice.finish_reason is not None:

                        finish_reason = choice.finish_reason

                    text = choice.delta.content

                    if text:

                        reply_parts.append(text)

                        yield encode_event(
                            "delta",
                            text=text
                        )

            finally:

                try:
                    await stream.close()
                finally:
                    reply_cost = await asyncio.to_thread(CostLogger().record, "reply_stream", result.model_name, usage)



        full_reply = "".join(reply_parts)

        if (
            finish_reason != "stop"
            or not full_reply.strip()
        ):

            yield encode_event(
                "error",
                message="Reply generation was incomplete"
            )

            return

        # Combine usage of both stages

        final_result = result.model_dump()



        final_result["suggested_reply"] = full_reply

        final_result["input_tokens"] += (
            usage.prompt_tokens if usage else 0
        )

        final_result["output_tokens"] += (
            usage.completion_tokens if usage else 0
        )

        final_result["total_tokens"] += (
            usage.total_tokens if usage else 0
        )

        final_result["usage_complete"] = (
            result.usage_complete
            and received_usage
        )

        if (
            result.cost_inr is None
            or reply_cost is None
        ):

            final_result["cost_inr"] = None

        else:

            final_result["cost_inr"] = round(
                result.cost_inr + reply_cost,
                8
            )

        final_result["latency_seconds"] = round(
            time.perf_counter() - start,
            4
        )

        validated = ClassifyResponse.model_validate(final_result)
        await asyncio.to_thread(cache.set, key, TriageResult.model_validate(validated.model_dump(include=set(TriageResult.model_fields))))
        yield encode_event(
            "done",
            result=validated.model_dump()
        )

    except asyncio.CancelledError:

        # Allow disconnected requests to be cancelled

        raise

    except OpenAIError:

        logger.warning(
            "Streaming provider request failed"
        )

        yield encode_event(
            "error",
            message="AI provider request failed"
        )

    except Exception:

        logger.exception(
            "Streaming classification failed"
        )

        yield encode_event(
            "error",
            message="Could not complete classification"
        )
