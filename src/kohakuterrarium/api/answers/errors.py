"""The HTTP answers to the typed errors of the framework."""

import asyncio
import sqlite3
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, Response
from kohakuvault.errors import KohakuVaultError
from starlette.exceptions import HTTPException

import kohakuterrarium.terrarium.service.node.unanswered as unanswered
from kohakuterrarium.errors import (
    ComputerRefusedError,
    ConflictError,
    KTError,
    NotFoundError,
    SessionDamagedError,
    UnansweredError,
    WorkspaceFileError,
    WorkspaceMoveError,
)
from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.laboratory._internal.client import (
    RequestEndedError,
    RequestTimeoutError,
)
from kohakuterrarium.modules.chat_app.base import ChatRefused
from kohakuterrarium.terrarium.drive.errors import (
    DriveBackpressureError,
    DriveError,
    DrivePermissionError,
    DriveRegistrationDisabledError,
    DriveRegistrationIncompatibleError,
    DriveRegistrationNotFoundError,
    DriveStorageError,
    DriveTransitionError,
)
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.fetching.errors import UnreachableError
from kohakuterrarium.utils.file.computer import (
    FULL,
    computer_refusal,
    disk_full,
    without_locks,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")
open_in_all_languages = deferred(
    "kohakuterrarium.session.occupancy.open_words:in_all_languages"
)

# Errors whose answer says more than a text.
_WITH_CODE = (
    ChatRefused,
    NodeStoppedError,
    SessionDamagedError,
    UnansweredError,
    WorkspaceFileError,
    WorkspaceMoveError,
)

# How a request without an answer ended; one that was lost is a bad gateway.
_UNANSWERED_STATUS = {
    unanswered.SLOW: 504,
    unanswered.START_SLOW: 504,
    unanswered.ADD_SLOW: 504,
    unanswered.STARTING: 503,
    unanswered.AWAY: 503,
}

_FILE_ERROR_STATUS = {
    "outside": 403,
    "denied": 403,
    "missing": 404,
    "not_running": 404,
    "away": 503,
    "exists": 409,
    "remote": 409,
    "too_large": 413,
    "binary": 415,
    "failed": 500,
    "refused": 503,
    "no_space": 507,
}


def kt_error_status(exc: KTError) -> int:
    """Map framework errors to HTTP while keeping Studio transport-agnostic.

    Not-found checks must precede value checks because some configuration errors
    inherit from both families.
    """
    if isinstance(exc, (NotFoundError, FileNotFoundError)):
        return 404
    if isinstance(exc, ComputerRefusedError):
        return 507 if exc.code == FULL else 503
    if isinstance(exc, UnansweredError):
        return _UNANSWERED_STATUS.get(exc.code, 502)
    if isinstance(exc, (NodeLostError, UnreachableError)):
        return 502
    if isinstance(exc, NodeStoppedError):
        return 503
    if isinstance(exc, WorkspaceFileError):
        return _FILE_ERROR_STATUS.get(exc.code, 400)
    if isinstance(exc, (ConflictError, NodeOperationError)):
        return 409
    if isinstance(exc, ValueError):
        return 400
    return 500


def said_in_all(text: str) -> dict[str, str]:
    """``text``, a reason in English, in every language of the page; empty without one."""
    return in_all_languages(text) or open_in_all_languages(text)


def _content(detail: Any) -> dict[str, Any]:
    """The body of a refusal: ``detail`` in English, and ``said`` for a config error or a
    session that is open elsewhere.

    ``said`` maps each language of the page to the same sentence.
    """
    text = detail.get("message") if isinstance(detail, dict) else detail
    said = said_in_all(text) if isinstance(text, str) else {}
    return {"detail": detail} | ({"said": said} if said else {})


async def http_error_handler(request: Request, exc: HTTPException) -> Response:
    """The usual answer to an ``HTTPException``, with ``said`` when it has one."""
    content = _content(exc.detail)
    if "said" not in content:
        return await http_exception_handler(request, exc)
    return JSONResponse(content, status_code=exc.status_code, headers=exc.headers)


async def kt_error_handler(request: Request, exc: KTError) -> JSONResponse:
    """Return a :class:`KTError` using the API's stable ``detail`` body shape."""
    exc = unanswered.told(exc) or exc
    if kt_error_status(exc) == 500:
        exc = disk_full(exc) or exc
    content = _content(str(exc))
    if isinstance(exc, _WITH_CODE):
        content |= exc.payload()
    if isinstance(exc, ComputerRefusedError):
        content["code"] = exc.code
    status = kt_error_status(exc)
    if status == 500:
        asked = f"{request.method} {request.url.path}"
        logger.error("Request failed", asked=asked, error=str(exc), exc_info=exc)
    return JSONResponse(status_code=status, content=content)


async def file_error_handler(request: Request, exc: OSError) -> JSONResponse:
    """Say why this computer refused a file; any other ``OSError`` stays a fault of KT."""
    return await _refused(request, exc, computer_refusal(exc) or disk_full(exc))


async def storage_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Say that the disk is full or that the share of KT's folder locks no files; what else
    a database or a node reports is a fault of KT."""
    refusal = disk_full(exc) or await asyncio.to_thread(
        without_locks, exc, config_dir()
    )
    return await _refused(request, exc, refusal)


async def _refused(
    request: Request, exc: Exception, refusal: ComputerRefusedError | None
) -> JSONResponse:
    if refusal is None:
        raise exc
    logger.warning("This computer refused a file", error=str(exc), exc_info=exc)
    return await kt_error_handler(request, refusal)


def drive_error_status(exc: DriveError) -> int:
    """Map Drive-specific failure semantics onto HTTP statuses.

    Invalid registration state and transitions are unprocessable, permission
    failures are forbidden, backpressure requests a retry, and all remaining
    cases retain the generic framework mapping.
    """
    if isinstance(exc, DrivePermissionError):
        return 403
    if isinstance(
        exc,
        (
            DriveTransitionError,
            DriveRegistrationNotFoundError,
            DriveRegistrationDisabledError,
            DriveRegistrationIncompatibleError,
        ),
    ):
        return 422
    if isinstance(exc, DriveBackpressureError):
        return 429
    if isinstance(exc, DriveStorageError):
        return 503
    return kt_error_status(exc)


async def drive_error_handler(request: Request, exc: DriveError) -> JSONResponse:
    """Drive-specific ``KTError`` → HTTP status (403/422/429 beyond the generic
    table), same ``{"detail": ...}`` body shape as :func:`kt_error_handler`."""
    _ = request
    return JSONResponse(
        status_code=drive_error_status(exc), content={"detail": str(exc)}
    )


async def lab_transport_error_handler(
    request: Request, exc: TimeoutError
) -> JSONResponse:
    """Map Laboratory transport failures onto gateway statuses: a
    request known to get no result is 502, a deadline expiry 504 —
    neither is an internal server error."""
    if (said := unanswered.told(exc)) is not None:
        return await kt_error_handler(request, said)
    status = 502 if isinstance(exc, RequestEndedError) else 504
    return JSONResponse(
        status_code=status,
        content={"detail": str(exc) or type(exc).__name__},
    )


def add_error_handlers(app: FastAPI) -> None:
    """Answer the typed errors of routes of ``app`` with their HTTP status."""
    app.add_exception_handler(HTTPException, http_error_handler)
    app.add_exception_handler(KTError, kt_error_handler)
    app.add_exception_handler(DriveError, drive_error_handler)
    app.add_exception_handler(OSError, file_error_handler)
    # A node tells its errors as ``RemoteEngineError``, which is a RuntimeError.
    for kind in (sqlite3.Error, KohakuVaultError, RuntimeError):
        app.add_exception_handler(kind, storage_error_handler)
    # Also for RequestEndedError, which is one of them.
    app.add_exception_handler(RequestTimeoutError, lab_transport_error_handler)


__all__ = [
    "add_error_handlers",
    "drive_error_handler",
    "drive_error_status",
    "file_error_handler",
    "http_error_handler",
    "kt_error_handler",
    "kt_error_status",
    "lab_transport_error_handler",
    "storage_error_handler",
]
