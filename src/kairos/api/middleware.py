"""Request size limits (pure ASGI, nothing is buffered to measure it).

Two checks: a declared ``Content-Length`` is refused before the app runs, and
the bytes actually streamed are counted as the app reads them, so a chunked or
lying client is stopped too. Header bytes are capped here as well, because the
server's own header limit depends on which HTTP implementation is in use.
"""

from __future__ import annotations

from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

DEFAULT_MAX_BODY_BYTES = 64 * 1024
DEFAULT_MAX_HEADER_BYTES = 16 * 1024


class BodyTooLarge(HTTPException):
    """An ``HTTPException`` so FastAPI re-raises it while parsing a body instead of masking it."""

    def __init__(self, limit: int) -> None:
        super().__init__(413, f"request body exceeds {limit} bytes")


class RequestLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        system = getattr(getattr(scope.get("app"), "state", None), "system", None)
        settings = getattr(system, "settings", None)
        max_body = getattr(settings, "max_body_bytes", DEFAULT_MAX_BODY_BYTES)
        if scope["method"] == "POST" and scope["path"] == "/v1/admin/ingest/csv":
            max_body = getattr(settings, "max_upload_bytes", max_body)
        max_header = getattr(settings, "max_header_bytes", DEFAULT_MAX_HEADER_BYTES)

        headers = scope.get("headers", [])
        if sum(len(name) + len(value) for name, value in headers) > max_header:
            await _reject(431, f"request headers exceed {max_header} bytes", scope, receive, send)
            return
        declared = next((value for name, value in headers if name == b"content-length"), None)
        if declared is not None:
            if not declared.isdigit():
                await _reject(400, "invalid Content-Length", scope, receive, send)
                return
            if int(declared) > max_body:
                await _reject(413, f"request body exceeds {max_body} bytes", scope, receive, send)
                return

        seen = 0

        async def counted() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > max_body:
                    raise BodyTooLarge(max_body)
            return message

        await self.app(scope, counted, send)


async def _reject(status: int, detail: str, scope: Scope, receive: Receive, send: Send) -> None:
    await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)
