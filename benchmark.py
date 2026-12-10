import os
import time
import asyncio
import argparse

from config.async_client import create_async_client

from services.async_classification import (
    process_batch_item
)


MESSAGES = [
    "Mera order 4471 kaha hai?",
    "Refund chahiye",
    "Phone kharab nikla",
    "Shop kab open hoti hai?",
    "Delivery charges kitne hain?",
    "Mera parcel abhi tak nahi aaya",
    "Wrong product mila refund do",
    "Customer support reply nahi karta",
    "Black shoes available hain?",
    "Visit my promotional website"
]


async def run_serial(client, semaphore, **options):

    start = time.perf_counter()

    results = []

    for index, message in enumerate(MESSAGES):

        result = await process_batch_item(
            client=client,
            message=message,
            index=index,
            semaphore=semaphore, **options
        )

        results.append(result)

    elapsed = time.perf_counter() - start

    return results, elapsed


async def run_concurrent(client, semaphore, **options):

    start = time.perf_counter()

    tasks = [
        process_batch_item(
            client=client,
            message=message,
            index=index,
            semaphore=semaphore, **options
        )

        for index, message in enumerate(MESSAGES)
    ]

    results = await asyncio.gather(*tasks)

    elapsed = time.perf_counter() - start

    return results, elapsed


def print_report(name, results, elapsed):

    successful = sum(
        item.status == "success"
        for item in results
    )

    failed = len(results) - successful

    print(f"\n{name}")

    print("-" * 35)

    print(f"Messages: {len(results)}")

    print(f"Successful: {successful}")

    print(f"Failed: {failed}")

    print(f"Total time: {elapsed:.2f}s")

    if any(item.cost_inr is None for item in results):

        print("Estimated cost: Unknown")

    else:

        cost = sum(
            item.cost_inr for item in results
        )

        print(f"Estimated cost: INR {cost:.6f}")

    return successful


class Fixture:
    def __init__(self):
        from types import SimpleNamespace
        from evaluate import FixtureClient
        self.fixture = FixtureClient()
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **kwargs):
        await asyncio.sleep(0.15)
        return self.fixture.create(**kwargs)

    async def close(self):
        pass


async def main(live, root):

    limit = int(
        os.getenv("MAX_CONCURRENT_REQUESTS", "10")
    )

    if limit < 1:

        raise ValueError(
            "Concurrency limit must be positive"
        )

    semaphore = asyncio.Semaphore(limit)

    client = create_async_client() if live else Fixture()

    try:

        print("Running serial benchmark...")

        serial_results, serial_time = (
            await run_serial(client, semaphore, directory=root, cache_enabled=False)
        )

        serial_success = print_report(
            "SERIAL RESULTS",
            serial_results,
            serial_time
        )

        print("\nRunning concurrent benchmark...")

        concurrent_results, concurrent_time = (
            await run_concurrent(client, semaphore, directory=root, cache_enabled=False)
        )

        concurrent_success = print_report(
            "CONCURRENT RESULTS",
            concurrent_results,
            concurrent_time
        )

        if (
            serial_success != len(MESSAGES)
            or concurrent_success != len(MESSAGES)
        ):

            print(
                "\nBenchmark incomplete: "
                "some classifications failed."
            )

            return

        speedup = serial_time / concurrent_time

        time_saved = (
            serial_time - concurrent_time
        )

        reduction = (
            time_saved / serial_time
        ) * 100

        print("\nFINAL COMPARISON")

        print("-" * 35)

        print(f"Serial time: {serial_time:.2f}s")

        print(
            f"Concurrent time: {concurrent_time:.2f}s"
        )

        print(f"Speedup: {speedup:.2f}x")

        print(f"Time saved: {time_saved:.2f}s")

        print(f"Time reduction: {reduction:.2f}%")

    finally:

        await client.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true"
    )

    args = parser.parse_args()

    from evaluate import evaluation_directory
    with evaluation_directory() as root:
        asyncio.run(main(args.live, root))
