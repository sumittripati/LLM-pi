import asyncio
import time
from types import SimpleNamespace

from openai import OpenAIError

from api_schemas import BatchItemResult, BatchResponse
from services.api_service import classify_for_api


async def classify_message(client, message, semaphore, customer_id=None, **options):
    # Run blocking storage and P2 orchestration in a worker. SDK I/O stays on
    # the owning event loop so all requests share the async connection pool.
    loop = asyncio.get_running_loop()

    def create(**kwargs):
        completion = client.chat.completions.create(**kwargs)
        return asyncio.run_coroutine_threadsafe(completion, loop).result()

    adapter = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    async with semaphore:
        return await asyncio.to_thread(classify_for_api, adapter, message, customer_id, **options)


async def process_batch_item(
    client,
    message: str,
    index: int,
    semaphore: asyncio.Semaphore, **options
) -> BatchItemResult:

    try:

        result = await classify_message(
            client=client,
            message=message,
            semaphore=semaphore, **options
        )

        return BatchItemResult(
            index=index,
            message=message,
            status="success",
            result=result,
            cost_inr=result.cost_inr
        )

    except OpenAIError:

        return BatchItemResult(
            index=index,
            message=message,
            status="error",
            error="AI provider request failed",
            cost_inr=None
        )

    except (ValueError, OSError):

        return BatchItemResult(
            index=index,
            message=message,
            status="error",
            error="Internal processing error",
            cost_inr=None
        )


async def classify_batch(
    client,
    messages: list[str],
    semaphore: asyncio.Semaphore, **options
) -> BatchResponse:

    start = time.perf_counter()

    tasks = [
        process_batch_item(
            client=client,
            message=message,
            index=index,
            semaphore=semaphore, **options
        )

        for index, message in enumerate(messages)
    ]

    results = await asyncio.gather(*tasks)

    successful = sum(
        item.status == "success"
        for item in results
    )

    failed = len(results) - successful

    if any(item.cost_inr is None for item in results):

        total_cost = None

    else:

        total_cost = round(
            sum(item.cost_inr for item in results),
            8
        )

    latency = time.perf_counter() - start

    return BatchResponse(
        total_messages=len(messages),
        successful=successful,
        failed=failed,
        results=results,
        total_cost_inr=total_cost,
        total_latency_seconds=round(latency, 4)
    )
