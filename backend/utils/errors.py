"""Consistent JSON error handling."""
from __future__ import annotations

import logging
import traceback

from flask import jsonify
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Raise from any route/service to return a consistent JSON error."""

    def __init__(self, status: int, message: str, code: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code or _default_code(status)
        self.details = details or {}

    def to_response(self):
        payload = {"success": False, "error": {"code": self.code, "message": self.message}}
        if self.details:
            payload["error"]["details"] = self.details
        response = jsonify(payload)
        response.status_code = self.status
        return response


def _default_code(status: int) -> str:
    return {
        400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 413: "PAYLOAD_TOO_LARGE",
        422: "VALIDATION_ERROR", 429: "RATE_LIMITED", 500: "INTERNAL_ERROR",
    }.get(status, "ERROR")


def success(data=None, message: str | None = None, status: int = 200):
    payload: dict = {"success": True, "data": data}
    if message is not None:
        payload["message"] = message
    response = jsonify(payload)
    response.status_code = status
    return response


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def _handle_api_error(error: ApiError):
        return error.to_response()

    @app.errorhandler(HTTPException)
    def _handle_http_error(error: HTTPException):
        code = error.code or 500
        messages = {
            400: "The request could not be understood.",
            404: "The requested resource was not found.",
            405: "This HTTP method is not allowed for this endpoint.",
            413: "The uploaded data is too large.",
        }
        return ApiError(code, messages.get(code, error.description or "Request error."), _default_code(code)).to_response()

    @app.errorhandler(Exception)
    def _handle_unexpected(error: Exception):
        logger.error("Unhandled error: %s\n%s", error, traceback.format_exc())
        return ApiError(500, "An unexpected server error occurred. Please try again.", "INTERNAL_ERROR").to_response()
