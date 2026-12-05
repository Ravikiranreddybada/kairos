"""Compatibility headers for endpoints scheduled for removal."""
from fastapi.responses import Response


def deprecated(response: Response, sunset: str, successor: str) -> None:
    response.headers["Deprecation"] = "true"
    response.headers["Sunset"] = sunset
    response.headers["Link"] = f'<{successor}>; rel="successor-version"'
