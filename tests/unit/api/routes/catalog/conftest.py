"""The catalog routes over a real workspace and a packages folder of the test."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.routes.catalog import (
    _deps,
    extensions,
    manifest,
    marketplace,
    modules,
    packages,
    schema,
    skills,
    validate,
    workspace,
)
from kohakuterrarium.api.routes.catalog.creatures import creatures, scan
from kohakuterrarium.packages import locations
from kohakuterrarium.studio.catalog.packages.scan import invalidate_scan_caches
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace

_ROUTERS = {
    "creatures": creatures,
    "extensions": extensions,
    "found": scan,
    "manifest": manifest,
    "marketplace": marketplace,
    "modules": modules,
    "packages": packages,
    "schema": schema,
    "skills": skills,
    "validate": validate,
    "workspace": workspace,
}


@pytest.fixture
async def shelf(tmp_path, monkeypatch):
    """``shelf.ask(method, url, status, **json)`` answers with the JSON; ``shelf.ws``
    is the open workspace and ``shelf.packages`` the folder of installed packages."""
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")
    monkeypatch.setattr(locations, "PROJECT_DIR", None)
    invalidate_scan_caches()
    root = tmp_path / "mine"
    root.mkdir()
    ws = LocalWorkspace.open(str(root))
    _deps.set_workspace(ws)
    app = FastAPI()
    for name, module in _ROUTERS.items():
        app.include_router(module.router, prefix=f"/{name}")

    async def ask(method: str, url: str, status: int = 200, /, **body):
        more = {"json": body} if body else {}
        answer = await http.request(method, url, **more)
        assert answer.status_code == status, answer.text
        return answer.json() if answer.content else None

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield SimpleNamespace(
            ask=ask, ws=ws, root=root, packages=tmp_path / "packages", home=tmp_path
        )
    _deps.set_workspace(None)
    invalidate_scan_caches()
