"""What a starter would write is shown before anything is written."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.api.routes.catalog import starters as starters_mod
from kohakuterrarium.packages import locations as loc_mod
from kohakuterrarium.studio.catalog.packages.scan import invalidate_scan_caches
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(starters_mod.router, prefix="/s")
    yield TestClient(app)
    catalog_deps.set_workspace(None)


def test_a_preview_shows_files_ref_and_entry_without_writing(
    client, tmp_path, monkeypatch
):
    body = {"kind": "plugins", "id": "tool_guard", "name": "guard"}
    plain = client.post("/s/preview", json=body).json()
    assert plain["ref"] == "modules/plugins/guard.py"
    paths = [f["path"] for f in plain["files"]]
    assert paths == ["modules/plugins/guard.py", "modules/plugins/guard.schema.json"]
    assert '"blocked_tools"' in plain["files"][1]["content"]
    assert plain["entry"] == {
        "name": "guard",
        "type": "custom",
        "module": "modules/plugins/guard.py",
        "class": "GuardPlugin",
    }

    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
    monkeypatch.setattr(loc_mod, "PROJECT_DIR", None)
    invalidate_scan_caches()
    root = loc_mod.ensure_local_project()
    catalog_deps.set_workspace(LocalWorkspace.open(root))
    sub = client.post("/s/preview", json={"kind": "subagents", "name": "look"}).json()
    assert sub["ref"] == "@/modules/subagents/look.py"
    assert sub["entry"]["config"] == "LOOK_CONFIG"
    body = {"kind": "creatures", "id": "coder", "name": "dev", "purpose": "Ships."}
    files = client.post("/s/preview", json=body).json()["files"]
    config, prompt = (file["content"] for file in files)
    assert "- name: bash" in config and "Ships." in prompt
    assert not (root / "modules" / "subagents" / "look.py").exists()
    assert not (root / "creatures" / "dev").exists()
    invalidate_scan_caches()
