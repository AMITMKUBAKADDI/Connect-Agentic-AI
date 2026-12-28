"""Typed domain exceptions mapped to consistent JSON HTTP error responses."""

from typing import Any


class AppError(Exception):
    """Base application exception with HTTP status and machine-readable code."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        code: str = "APP_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


class AuthenticationError(AppError):
    def __init__(self, message: str = "Invalid or expired authentication token.", *, code: str = "UNAUTHORIZED") -> None:
        super().__init__(message, status_code=401, code=code)


class ForbiddenError(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action.", *, code: str = "FORBIDDEN") -> None:
        super().__init__(message, status_code=403, code=code)


class NotFoundError(AppError):
    def __init__(self, message: str = "Requested resource was not found.", *, code: str = "NOT_FOUND") -> None:
        super().__init__(message, status_code=404, code=code)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict.", *, code: str = "CONFLICT", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, status_code=409, code=code, details=details)


class ServiceUnavailableError(AppError):
    def __init__(self, message: str = "Dependent service is not configured or unavailable.", *, code: str = "SERVICE_UNAVAILABLE") -> None:
        super().__init__(message, status_code=503, code=code)
