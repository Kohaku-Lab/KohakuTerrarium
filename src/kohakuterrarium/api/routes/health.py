"""Expose cheap liveness and mode-aware readiness checks.

Liveness reports whether the HTTP process is serving requests. Readiness also
requires the lab host transport to be listening in ``lab-host`` mode. Neither
route performs disk or LLM I/O so infrastructure can poll them frequently.
"""

import os
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

from kohakuterrarium.api.routing import Router
from kohakuterrarium.llm.scripted_model import scripted_models

router = Router()


@router.get("/healthz")
async def healthz(process: int = 0) -> dict[str, str]:
    """Liveness: process is up and serving HTTP; ``model`` tells a scripted server.

    ``process`` comes back when it is the server's own, or the one that started it.
    """
    said = {"status": "ok"}
    if scripted_models():
        said["model"] = "scripted"
    if process and process in (os.getpid(), os.getppid()):
        said["process"] = str(process)
    return said


@router.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    """Report whether all mode-specific services can accept work.

    A server started with ``lab-host`` is ready once workers can connect; incomplete
    startup returns 503 so upstream traffic remains withheld.
    """
    app = request.app
    lab_mode = getattr(app.state, "lab_mode", "standalone")
    body: dict[str, Any] = {"mode": lab_mode}

    if lab_mode == "lab-host":
        door = getattr(app.state, "lab_door", None)
        joining = getattr(app.state, "joining", None)
        by_switch = joining is not None and not joining.given
        if not by_switch and (door is None or not door.is_open):
            body["status"] = "not_ready"
            body["reason"] = "lab transport not listening"
            return JSONResponse(body, status_code=503)
        body["lab_bind"] = getattr(app.state, "lab_bind", None)

    body["status"] = "ready"
    return JSONResponse(body, status_code=200)
