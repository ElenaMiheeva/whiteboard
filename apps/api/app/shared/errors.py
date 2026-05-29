"""Единый формат ошибок API.

Все обработанные исключения превращаются в:
{
  "error": {
    "code": "AUTH_INVALID_CREDENTIALS",
    "message": "Email or password is incorrect",
    "details": {...}                 # опционально
  }
}
"""

from __future__ import annotations

from typing import Any

from fastapi import status


class AppError(Exception):
    """Базовое доменное исключение."""

    code: str = "INTERNAL_ERROR"
    http_status: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    message: str = "Internal server error"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.details = details or {}


# --- 4xx ---


class ValidationFailed(AppError):
    code = "VALIDATION_FAILED"
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY
    message = "Request payload is invalid"


class Unauthorized(AppError):
    code = "UNAUTHORIZED"
    http_status = status.HTTP_401_UNAUTHORIZED
    message = "Authentication required"


class InvalidCredentials(AppError):
    code = "AUTH_INVALID_CREDENTIALS"
    http_status = status.HTTP_401_UNAUTHORIZED
    message = "Email or password is incorrect"


class TokenExpired(AppError):
    code = "AUTH_TOKEN_EXPIRED"
    http_status = status.HTTP_401_UNAUTHORIZED
    message = "Token expired"


class TokenInvalid(AppError):
    code = "AUTH_TOKEN_INVALID"
    http_status = status.HTTP_401_UNAUTHORIZED
    message = "Token is invalid"


class Forbidden(AppError):
    code = "FORBIDDEN"
    http_status = status.HTTP_403_FORBIDDEN
    message = "Operation is not permitted"


class NotFound(AppError):
    code = "NOT_FOUND"
    http_status = status.HTTP_404_NOT_FOUND
    message = "Resource not found"


class Conflict(AppError):
    code = "CONFLICT"
    http_status = status.HTTP_409_CONFLICT
    message = "Resource conflict"


class RateLimited(AppError):
    code = "RATE_LIMITED"
    http_status = status.HTTP_429_TOO_MANY_REQUESTS
    message = "Too many requests"


# --- specific ---


class EmailAlreadyTaken(Conflict):
    code = "AUTH_EMAIL_TAKEN"
    message = "Email is already registered"


class BoardAccessDenied(Forbidden):
    code = "BOARD_ACCESS_DENIED"
    message = "You do not have access to this board"


class BoardNotFound(NotFound):
    code = "BOARD_NOT_FOUND"
    message = "Board not found"


class CannotDemoteSelf(Forbidden):
    code = "MEMBER_CANNOT_DEMOTE_SELF"
    message = "Owner cannot change their own role"