import os
import asyncio
import logging

from contextlib import asynccontextmanager

from fastapi import (
    FastAPI,
    Request,
    HTTPException
)

from openai import (
    OpenAIError,
    AuthenticationError,
    RateLimitError,
    APITimeoutError,
    APIConnectionError
)

from config.async_client import create_async_client

from api_schemas import (
    ClassifyRequest,
    ClassifyResponse,
    BatchRequest,
    BatchResponse,
    HealthResponse
)

from services.async_classification import (
    classify_message,
    classify_batch
)


logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = int(os.getenv("MAX_MESSAGE_LENGTH", "4000"))

MAX_BATCH_SIZE = int(os.getenv("MAX_BATCH_SIZE", "10"))


@asynccontextmanager
async def lifespan(app: FastAPI):

    concurrency_limit = int(
        os.getenv(
            "MAX_CONCURRENT_REQUESTS",
            "10"
        )
    )

    if concurrency_limit < 1:

        raise ValueError(
            "Concurrency limit must be positive"
        )

    app.state.semaphore = asyncio.Semaphore(
        concurrency_limit
    )

    app.state.rate_limiter = RateLimiter(int(os.getenv("RATE_LIMIT_REQUESTS", "20")),
                                         int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")))
    app.state.client = None

    if os.getenv("OPENAI_API_KEY"):

        app.state.client = create_async_client()

    try:

        yield

    finally:

        if app.state.client is not None:

            await app.state.client.close()


app = FastAPI(
    title="Reply Desk API",
    description="Async AI customer support service",
    version="1.0.0",
    lifespan=lifespan
)


from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from middleware.request_guard import RequestGuardMiddleware
from services.streaming import stream_classification
from utils.rate_limiter import RateLimiter
from utils.api_errors import http_error_handler, validation_error_handler, unexpected_error_handler

app.add_exception_handler(StarletteHTTPException, http_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(Exception, unexpected_error_handler)
app.add_middleware(RequestGuardMiddleware, max_body_bytes=int(os.getenv("MAX_BODY_BYTES", "262144")))

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("ALLOWED_ORIGINS", os.getenv("CORS_ORIGINS", "")).split(",") if origin.strip()],
    expose_headers=["X-Request-ID", "X-Process-Time", "Retry-After"],
    allow_methods=["POST", "GET"], allow_headers=["Content-Type"],
)


def validate_message(message: str) -> str:

    if not message.strip():

        raise HTTPException(
            status_code=400,
            detail="Customer message cannot be empty"
        )

    if len(message) > MAX_MESSAGE_LENGTH:

        raise HTTPException(
            status_code=413,
            detail=f"Message exceeds {MAX_MESSAGE_LENGTH} characters"
        )

    return message.strip()


def get_client(request: Request):

    client = request.app.state.client

    if client is None:

        raise HTTPException(
            status_code=503,
            detail="AI service is not configured"
        )

    return client


@app.get("/")
def root():

    return {
        "message": "Welcome to Reply Desk API",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get(
    "/health",
    response_model=HealthResponse
)
def health():

    return {
        "status": "ok",
        "service": "reply-desk-api"
    }


@app.post(
    "/classify",
    response_model=ClassifyResponse
)
async def classify(
    payload: ClassifyRequest,
    request: Request
):

    if payload.customer_id is not None and not payload.customer_id.strip():
        raise HTTPException(400, "Customer ID cannot be blank")
    message = validate_message(payload.message)

    client = get_client(request)

    try:

        return await classify_message(
            client=client,
            message=message,
            customer_id=payload.customer_id,
            semaphore=request.app.state.semaphore
        )

    except AuthenticationError:

        raise HTTPException(
            status_code=503,
            detail="AI service configuration error"
        )

    except RateLimitError:

        raise HTTPException(
            status_code=503,
            detail="AI service temporarily unavailable"
        )

    except APITimeoutError:

        raise HTTPException(
            status_code=504,
            detail="AI request timed out"
        )

    except APIConnectionError:

        raise HTTPException(
            status_code=503,
            detail="AI provider unavailable"
        )

    except OpenAIError:

        raise HTTPException(
            status_code=502,
            detail="AI provider request failed"
        )

    except ValueError as error:
        if "conversation changed" in str(error):
            raise HTTPException(409, "Conversation changed. Retry this message.") from error
        raise HTTPException(500, "Internal processing error") from error

    except OSError:

        logger.exception("Classification failed")

        raise HTTPException(
            status_code=500,
            detail="Internal processing error"
        )


@app.post(
    "/batch",
    response_model=BatchResponse
)
async def batch(
    payload: BatchRequest,
    request: Request
):

    if not payload.messages:

        raise HTTPException(
            status_code=400,
            detail="Batch cannot be empty"
        )

    if len(payload.messages) > MAX_BATCH_SIZE:

        raise HTTPException(
            status_code=413,
            detail=f"Maximum {MAX_BATCH_SIZE} messages allowed"
        )

    messages = [
        validate_message(message)
        for message in payload.messages
    ]

    client = get_client(request)

    return await classify_batch(
        client=client,
        messages=messages,
        semaphore=request.app.state.semaphore
    )

@app.post("/classify/stream", response_class=StreamingResponse)
async def classify_stream(payload: ClassifyRequest, request: Request):
    message = validate_message(payload.message)
    if payload.customer_id is not None and not payload.customer_id.strip():
        raise HTTPException(400, "Customer ID cannot be blank")
    events = stream_classification(get_client(request), message, request.app.state.semaphore,
                                   customer_id=payload.customer_id)
    return StreamingResponse(events, media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
