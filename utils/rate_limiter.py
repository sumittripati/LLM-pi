
import time
import math
import asyncio

from collections import deque


class RateLimiter:

    def __init__(
        self,
        max_requests: int = 20,
        window_seconds: int = 60,
        max_clients: int = 10000
    ):

        if min(
            max_requests,
            window_seconds,
            max_clients
        ) < 1:

            raise ValueError(
                "Rate limit settings must be positive"
            )

        self.max_requests = max_requests

        self.window_seconds = window_seconds

        self.max_clients = max_clients

        self.clients = {}

        self.lock = asyncio.Lock()


    async def allow(
        self,
        client_id: str
    ) -> tuple[bool, int]:

        async with self.lock:

            now = time.monotonic()

            cutoff = now - self.window_seconds

            # Remove expired client records

            for key, timestamps in list(
                self.clients.items()
            ):

                while (
                    timestamps
                    and timestamps[0] <= cutoff
                ):

                    timestamps.popleft()

                if not timestamps:

                    self.clients.pop(key, None)

            # Limit memory growth

            if client_id not in self.clients:

                if len(self.clients) >= self.max_clients:

                    return False, self.window_seconds

                self.clients[client_id] = deque()

            timestamps = self.clients[client_id]

            # Check request limit

            if len(timestamps) >= self.max_requests:

                retry_after = math.ceil(
                    timestamps[0]
                    + self.window_seconds
                    - now
                )

                return False, max(1, retry_after)

            # Record accepted request

            timestamps.append(now)

            return True, 0
