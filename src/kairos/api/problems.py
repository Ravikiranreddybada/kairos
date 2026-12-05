"""RFC 7807 problem responses shared by the HTTP boundary."""
from fastapi.responses import JSONResponse

from kairos.observability import current_trace_id


def problem(status: int, title: str, detail: str) -> JSONResponse:
    return JSONResponse({"type": f"https://kairos.dev/problems/{status}", "title": title, "status": status, "detail": detail, "trace_id": current_trace_id()}, status_code=status, media_type="application/problem+json")
