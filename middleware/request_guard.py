
import time
import uuid
import logging

from utils.api_errors import error_response


logger = logging.getLogger(__name__)


class RequestGuardMiddleware:

    def __init__(
        self,
        app,
        max_body_bytes: int = 262144
    ):

        if max_body_bytes < 1:

            raise ValueError(
                "Body size limit must be positive"
            )

        self.app = app

        self.max_body_bytes = max_body_bytes


    async def __call__(
        self,
        scope,
        receive,
        send
    ):

        if scope["type"] != "http":

            await self.app(scope, receive, send)

            return

        request_id = uuid.uuid4().hex

        scope.setdefault(
            "state", {}
        )["request_id"] = request_id

        start = time.perf_counter()

        response_started = False


        async def send_with_headers(message):

            nonlocal response_started

            if message["type"] == "http.response.start":

                response_started = True

                headers = list(
                    message.get("headers", [])
                )

                headers = [
                    (key, value)
                    for key, value in headers
                    if key.lower() != b"x-request-id"
                ]

                headers.append((
                    b"x-request-id",
                    request_id.encode("ascii")
                ))

                elapsed = time.perf_counter() - start

                headers.append((
                    b"x-process-time",
                    f"{elapsed:.4f}".encode("ascii")
                ))

                message["headers"] = headers

            await send(message)


        async def reject(
            status,
            code,
            message,
            headers=None
        ):

            response = error_response(
                status_code=status,
                code=code,
                message=message,
                request_id=request_id,
                headers=headers
            )

            await response(
                scope,
                receive,
                send_with_headers
            )


        try:

            # Protect paid API endpoints

            protected = (
                scope["method"] == "POST"
                and scope["path"] in {
                    "/classify",
                    "/classify/stream",
                    "/batch"
                }
            )

            if protected:

                client = scope.get("client")

                client_id = (
                    client[0]
                    if client
                    else "unknown"
                )

                limiter = (
                    scope["app"].state.rate_limiter
                )

                allowed, retry_after = (
                    await limiter.allow(client_id)
                )

                if not allowed:

                    await reject(
                        429,
                        "RATE_LIMIT_EXCEEDED",
                        "Too many requests. Try again later.",
                        headers={
                            "Retry-After": str(retry_after)
                        }
                    )

                    return

            if scope["method"] != "POST":
                await self.app(scope, receive, send_with_headers)
                return

            # Read actual request body

            body = bytearray()

            while True:

                event = await receive()

                if event["type"] == "http.disconnect":

                    return

                if event["type"] != "http.request":

                    continue

                chunk = event.get("body", b"")

                if (
                    len(body) + len(chunk)
                    > self.max_body_bytes
                ):

                    await reject(
                        413,
                        "BODY_TOO_LARGE",
                        "HTTP request body is too large"
                    )

                    return

                body.extend(chunk)

                if not event.get("more_body", False):

                    break

            if protected and not body.strip():
                await reject(400, "EMPTY_BODY", "Request body is empty")
                return

            # Replay body to FastAPI

            delivered = False

            async def replay_receive():

                nonlocal delivered

                if not delivered:

                    delivered = True

                    return {
                        "type": "http.request",
                        "body": bytes(body),
                        "more_body": False
                    }

                return await receive()

            await self.app(
                scope,
                replay_receive,
                send_with_headers
            )

        except Exception:

            logger.exception(
                "Request failed. Request ID: %s",
                request_id
            )

            if response_started:

                raise

            await reject(
                500,
                "INTERNAL_ERROR",
                "An unexpected server error occurred"
            )
