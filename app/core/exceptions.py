"""Custom exceptions and FastAPI exception handlers."""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logger import get_logger

log = get_logger()


class WATIException(Exception):
    """Raised when WATI API operations fail."""


class DatabaseException(Exception):
    """Raised when MySQL operations fail."""


class SessionNotFoundException(Exception):
    """Raised when Redis session does not exist."""


class PatientNotFoundException(Exception):
    """Raised when no patient record is found for query."""


class AppointmentNotFoundException(Exception):
    """Raised when no appointment record is found for query."""


async def _error_response(request: Request, status_code: int, detail: str) -> JSONResponse:
    """Build a standardized JSON error response."""

    return JSONResponse(
        status_code=status_code,
        content={
            "error": detail,
            "path": request.url.path,
            "method": request.method,
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register custom and global exception handlers for the API."""

    @app.exception_handler(WATIException)
    async def wati_exception_handler(request: Request, exc: WATIException) -> JSONResponse:
        log.exception("WATI operation failed: {}", exc)
        return await _error_response(request, status.HTTP_502_BAD_GATEWAY, str(exc))

    @app.exception_handler(DatabaseException)
    async def database_exception_handler(request: Request, exc: DatabaseException) -> JSONResponse:
        log.exception("Database operation failed: {}", exc)
        return await _error_response(request, status.HTTP_500_INTERNAL_SERVER_ERROR, str(exc))

    @app.exception_handler(SessionNotFoundException)
    async def session_not_found_handler(request: Request, exc: SessionNotFoundException) -> JSONResponse:
        log.warning("Session lookup failed: {}", exc)
        return await _error_response(request, status.HTTP_404_NOT_FOUND, str(exc))

    @app.exception_handler(PatientNotFoundException)
    async def patient_not_found_handler(request: Request, exc: PatientNotFoundException) -> JSONResponse:
        log.warning("Patient lookup failed: {}", exc)
        return await _error_response(request, status.HTTP_404_NOT_FOUND, str(exc))

    @app.exception_handler(AppointmentNotFoundException)
    async def appointment_not_found_handler(request: Request, exc: AppointmentNotFoundException) -> JSONResponse:
        log.warning("Appointment lookup failed: {}", exc)
        return await _error_response(request, status.HTTP_404_NOT_FOUND, str(exc))

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        log.warning("Request validation error: {}", exc)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": "Validation failed",
                "details": exc.errors(),
                "path": request.url.path,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        log.exception("Unhandled server exception: {}", exc)
        return await _error_response(
            request,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "An unexpected internal error occurred",
        )
