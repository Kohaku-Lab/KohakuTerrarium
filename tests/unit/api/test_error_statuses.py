"""Which HTTP status an error of the framework becomes."""

import errno
import sqlite3

import httpx
import pytest
from kohakuvault.errors import KohakuVaultError

from kohakuterrarium.api.app import create_app
from kohakuterrarium.errors import (
    ComputerRefusedError,
    ConflictError,
    KTError,
    NotFoundError,
    SessionError,
    SessionLockedError,
    SessionNotResumableError,
)
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestFailedError,
    RequestRefusedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.terrarium.drive.errors import (
    DriveBackpressureError,
    DriveConflictError,
    DriveNotFoundError,
    DrivePermissionError,
    DriveRegistrationDisabledError,
    DriveStorageError,
    DriveTransitionError,
)
from kohakuterrarium.terrarium.service.node.link import (
    NodeFailedError,
    NodeLostError,
)
from kohakuterrarium.terrarium.service.remote import RemoteEngineError
from kohakuterrarium.utils.file.computer import computer_refusal


@pytest.mark.parametrize(
    "error, status",
    [
        (NotFoundError("why"), 404),
        (ComputerRefusedError("no_space", "why"), 507),
        (ComputerRefusedError("denied", "why"), 503),
        (ConflictError("why"), 409),
        (SessionLockedError("why", holder_pid=4242), 409),
        (SessionNotResumableError("why"), 400),
        (SessionError("why"), 500),
        (KTError("why"), 500),
        (NodeLostError("why"), 502),
        (RequestTimeoutError("why"), 504),
        (RequestAbortedError("why"), 502),
        (ServiceNotAvailableError("why"), 502),
        (RequestFailedError("why"), 502),
        (RequestRefusedError("why"), 502),
        (DriveNotFoundError("why"), 404),
        (DriveConflictError("why", expected_revision=1, actual_revision=3), 409),
        (DrivePermissionError("why"), 403),
        (DriveRegistrationDisabledError("why"), 422),
        (DriveTransitionError("why"), 422),
        (DriveBackpressureError("why"), 429),
        (DriveStorageError("why"), 503),
        (RequestTimeoutError(), 504),
    ],
)
async def test_an_error_reaches_the_page_with_its_status_and_its_words(
    error, status, caplog
):
    app = create_app()

    @app.get("/api/fails")
    async def fails():
        raise error

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        answer = await http.get("/api/fails")
    assert answer.status_code == status
    words = "why" if "why" in str(error) else type(error).__name__
    assert words in str(answer.json()["detail"])
    # An answer that says no more than "error of the server" is explained in the log.
    # Threads that other tests left behind write to it too.
    explained = [
        one.asked for one in caplog.records if one.exc_info and hasattr(one, "asked")
    ]
    assert explained == ["GET /api/fails"] * (status == 500)


FULL_AS_TOLD = computer_refusal(OSError(errno.ENOSPC, "No space"), "garden.kohakutr")


@pytest.mark.parametrize(
    "error, status",
    [
        (sqlite3.OperationalError("database or disk is full"), 507),
        (KohakuVaultError("SQLite error: database or disk is full"), 507),
        (OSError(errno.ENOSPC, "No space left on device"), 507),
        (NodeFailedError("[Errno 28] No space left on device"), 507),
        (RemoteEngineError("engine", "[WinError 112] Zu wenig Platz"), 507),
        (RemoteEngineError("engine", str(FULL_AS_TOLD)), 507),
        (sqlite3.OperationalError("no such table: users"), 500),
        (RuntimeError("why"), 500),
    ],
)
async def test_a_full_disk_is_told_wherever_it_showed(error, status):
    app = create_app()

    @app.get("/api/fails")
    async def fails():
        raise error

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        answer = await http.get("/api/fails")
    assert answer.status_code == status
    if status == 507:
        assert "ja" in answer.json()["said"]
