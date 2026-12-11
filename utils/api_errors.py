
import logging

from fastapi import Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from starlette.exceptions import (
    HTTPException as StarletteHTTPException
)


logger = logging.getLogger(__name__)


class APIError(HTTPException):

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict | None = None
    ):

        super().__init__(
            status_code=status_code,
            detail=message,
            headers=headers
        )

        self.code = code


def error_response(
    status_code: int,
    code: str,
    message: str,
    request_id: str = "unknown",
    headers: dict | None = None
):

    response_headers = dict(headers or {})

    response_headers["X-Request-ID"] = request_id

    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id
            }
        },
        headers=response_headers
    )


async def http_error_handler(
    request: Request,
    exc: StarletteHTTPException
):

    return error_response(
        status_code=exc.status_code,
        code=getattr(
            exc,
            "code",
            f"HTTP_{exc.status_code}"
        ),
        message=str(exc.detail),
        request_id=getattr(
            request.state,
            "request_id",
            "unknown"
        ),
        headers=exc.headers
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError
):

    return error_response(
        status_code=422,
        code="INVALID_REQUEST",
        message="Request body does not match the required schema",
        request_id=getattr(
            request.state,
            "request_id",
            "unknown"
        )
    )


async def unexpected_error_handler(
    request: Request,
    exc: Exception
):

    request_id = getattr(
        request.state,
        "request_id",
        "unknown"
    )

    logger.error(
        "Unexpected error. Request ID: %s",
        request_id,
        exc_info=(
            type(exc),
            exc,
            exc.__traceback__
        )
    )

    return error_response(
        status_code=500,
        code="INTERNAL_ERROR",
        message="An unexpected server error occurred",
        request_id=request_id
    )
