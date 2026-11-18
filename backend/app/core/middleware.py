"""Request context middleware: request id, access logging, and last-resort error handling.

Implemented as pure ASGI middleware (not BaseHTTPMiddleware) so the request-id context variable is
visible to the whole request, and so unhandled exceptions can be turned into the standard 500
envelope *with* the request id header.
"""

import json
import logging
import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_body
from app.core.logging import request_id_ctx

logger = logging.getLogger("app.request")

REQUEST_ID_HEADER = "x-request-id"
# Accept client-supplied ids only if they are short and safe to log.
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._incoming_request_id(scope) or uuid.uuid4().hex
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((REQUEST_ID_HEADER.encode(), request_id.encode()))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            logger.exception(
                "request.unhandled_error", extra={"method": scope["method"], "path": scope["path"]}
            )
            if response_started:
                raise
            status_code = 500
            await self._send_internal_error(send_wrapper)
        finally:
            logger.info(
                "request.completed",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],  # path only: query strings may contain personal data
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    # Set by the auth dependency (request.state shares scope["state"]).
                    "user_id": scope.get("state", {}).get("user_id"),
                },
            )
            request_id_ctx.reset(token)

    @staticmethod
    def _incoming_request_id(scope: Scope) -> str | None:
        for name, value in scope.get("headers", []):
            if name == REQUEST_ID_HEADER.encode():
                candidate = value.decode("latin-1")
                return candidate if _VALID_REQUEST_ID.match(candidate) else None
        return None

    @staticmethod
    async def _send_internal_error(send: Send) -> None:
        body = json.dumps(error_body("INTERNAL_ERROR", "An unexpected error occurred.")).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 500,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
