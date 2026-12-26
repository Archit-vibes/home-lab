"""The error body of the HTTP API (contracts section 7)."""

from __future__ import annotations

from fastapi.responses import JSONResponse

STATUS = {
    "bad_request": 400,
    "locked": 401,
    "no_match": 401,
    "bad_origin": 403,
    "not_found": 404,
    "conflict": 409,
    "too_large": 413,
    "pin_locked": 429,
    "error": 500,
    "unavailable": 503,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def error_response(code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=STATUS[code])
