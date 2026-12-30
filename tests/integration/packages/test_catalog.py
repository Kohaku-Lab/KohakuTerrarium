"""A package from the folder of its author to every place that lists what it brings.

Through the ``kt`` command and the HTTP API on one configuration; only the model
is scripted.
"""

import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.packages.slots import ui as ui_slot
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.packages.git_tree import Tree
from tests.helpers.terminal.kt_here import editor_that_adds, kt_here

pytestmark = pytest.mark.timeout(60)

GARDENER = """\
name: gardener
description: looks after the plants
system_prompt: "You water what is dry."
tool_format: bracket
input: {type: none}
output: {type: stdout}
tools:
  - name: read
  - {name: water, type: package}
mcp_servers:
  - name: weather
"""
CODE = '''\
"""What the garden package brings."""

from kohakuterrarium.terrarium.drive.registration.registration import (
    GenericDriveRegistration,
)


class WaterTool:
    def __init__(self, place: str, amount: int = 3, *, config=None, slow: bool = False):
        self.place = place


class Season:
    def __init__(self, options: dict | None = None):
        self.options = options or {}


class HarvestDrive(GenericDriveRegistration):
    name = "harvest"
    kind = "harvest"

    def configure(self, options):
        self.basket = options["basket"]
'''
MANIFEST = {
    "name": "garden",
    "version": "1.2.0",
    "creatures": [{"name": "gardener", "description": "looks after the plants"}],
    "terrariums": [{"name": "greenhouse"}],
    "tools": [{"name": "water", "module": "garden_kit", "class": "WaterTool"}],
    "plugins": [{"name": "season", "module": "garden_kit", "class": "Season"}],
    "triggers": [{"name": "sunrise", "module": "garden_kit", "class": "Sunrise"}],
    "io": [
        {"name": "bell", "module": "garden_kit", "class": "BellInput"},
        {"name": "lamp", "module": "garden_kit", "class": "LampOutput"},
    ],
    "drive_registrations": [
        {
            "name": "harvest",
            "kind": "harvest",
            "module": "garden_kit",
            "class": "HarvestDrive",
            "option_schema": {"basket": {"type": "int"}},
            "option_defaults": {"basket": 4},
        }
    ],
    "ui": {
        "entry": "ui/index.js",
        "contributes": [{"kind": "settings", "id": "beds", "label": "Beds"}],
    },
}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.chdir(tmp_path)
    catalog_deps.set_workspace(None)
    set_service(None)
    with TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)
    catalog_deps.set_workspace(None)


@pytest.fixture
def kt(monkeypatch, capsys) -> Callable[..., str]:
    return kt_here(monkeypatch, capsys)


def _write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def _garden(root: Path) -> Path:
    greenhouse = {
        "terrarium": {
            "name": "greenhouse",
            "creatures": [
                {
                    "name": "guard",
                    "base_config": "../../creatures/gardener",
                    "mcp_servers": [{"name": "doors"}],
                }
            ],
        }
    }
    _write(
        root,
        {
            "kohaku.yaml": yaml.safe_dump(MANIFEST),
            "creatures/gardener/config.yaml": GARDENER,
            "terrariums/greenhouse/terrarium.yaml": yaml.safe_dump(greenhouse),
            "garden_kit.py": CODE,
            "ui/index.js": "export default () => {}\n",
        },
    )
    return root


def _named(client: TestClient, path: str) -> dict[str, dict]:
    answer = client.get(path)
    assert answer.status_code == 200, answer.text
    return {entry["name"]: entry for entry in answer.json()}


def _start(client: TestClient) -> dict:
    started = client.post(
        "/api/sessions/active/agents",
        json={"config_path": "@garden/creatures/gardener"},
    )
    assert started.status_code == 200, started.text
    return started.json()


def test_a_linked_package_is_seen_everywhere_until_it_goes(
    client, kt, tmp_path, monkeypatch
):
    source = _garden(tmp_path / "source" / "garden")
    kt("install", "-e", str(source))

    # Its creatures, by name, by reference and with what is in them.
    listed = _named(client, "/api/catalog/packages")
    assert listed["gardener"]["source"] == listed["greenhouse"]["source"] == "garden"
    assert listed["gardener"]["tools"] == ["read", "water"]
    assert listed["greenhouse"]["creatures"] == ["guard"]
    scanned = _named(client, "/api/catalog/creatures-scan")
    assert scanned["gardener"]["path"] == "@garden/creatures/gardener"
    scanned = _named(client, "/api/catalog/terrariums-scan")
    assert scanned["greenhouse"]["path"] == "@garden/terrariums/greenhouse"
    told = kt("info", "@garden/creatures/gardener")
    assert "looks after the plants" in told and "water" in told
    assert "water" in kt("extension", "info", "garden")

    # Its modules, each in the list of its kind only.
    for kind, name in [
        ("tools", "water"),
        ("plugins", "season"),
        ("triggers", "sunrise"),
        ("inputs", "bell"),
        ("outputs", "lamp"),
    ]:
        entries = _named(client, f"/api/catalog/builtins/{kind}")
        assert entries[name]["source"] == "package:garden", kind
    assert "lamp" not in _named(client, "/api/catalog/builtins/inputs")
    found = client.get("/api/registry/extensions/tool/water").json()
    assert (found["package"], found["package_version"]) == ("garden", "1.2.0")

    # The form of its tool comes from the code, without running it.
    _write(source, {"garden_kit.py": CODE + "\nraise RuntimeError('was run')\n"})
    client.post("/api/catalog/workspace/open", json={"path": str(tmp_path)})
    asked = {"kind": "tools", "type": "package", "module": "garden_kit"}
    form = client.post(
        "/api/catalog/schema", json={**asked, "class_name": "WaterTool"}
    ).json()
    assert [
        (one["name"], one["type_hint"], one["default"], one["required"])
        for one in form["params"]
    ] == [("place", "str", None, True), ("amount", "int", 3, False)] + [
        ("slow", "bool", False, False)
    ]
    missing = client.post("/api/catalog/schema", json={**asked, "class_name": "Gone"})
    assert missing.json()["warnings"][0]["code"] == "class_not_found"
    _write(source, {"garden_kit.py": CODE})

    # Who needs which MCP server, also a creature inside a terrarium.
    def users(server: str) -> list[tuple[str, str]]:
        found = client.get(f"/api/settings/mcp/{server}/usage").json()
        return [(one["kind"], one["name"]) for one in found]

    assert users("weather") == [("creature", "gardener")]
    assert users("doors") == [("terrarium", "greenhouse")]
    assert users("mail") == []

    # Its part of the page, until it is switched off.
    def token() -> object:
        return client.post("/api/extensions/ui/asset-token", json={"package": "garden"})

    page_file = f"/api/ext/garden/ui/{token().json()['token']}/index.js"
    assert client.get(page_file).text == "export default () => {}\n"
    [shown] = client.put("/api/extensions/ui/garden", json={"enabled": False}).json()[
        "packages"
    ]
    assert shown["enabled"] is False and token().status_code == 404
    [shown] = client.put("/api/extensions/ui/garden", json={"enabled": None}).json()[
        "packages"
    ]
    assert shown["enabled"] is True and token().status_code == 200
    # The page says so when its author names other versions of KohakuTerrarium.
    assert shown["fits"] is True
    newer = {**MANIFEST, "version": "0.9.9", "framework": ">=1.0,<2.0"}
    _write(source, {"kohaku.yaml": yaml.safe_dump(newer)})
    monkeypatch.setattr(ui_slot, "SCAN_WINDOW_SECONDS", 0)
    [shown] = client.get("/api/extensions/ui").json()["packages"]
    assert (shown["version"], shown["fits"], shown["enabled"]) == ("0.9.9", False, True)
    _write(source, {"kohaku.yaml": yaml.safe_dump(MANIFEST)})
    unknown = client.put("/api/extensions/ui/nobody", json={"enabled": True})
    assert unknown.status_code == 404

    # A creature that works here is told that it may start one.
    llm = ScriptedLLM(["[/group_status]\n[group_status/]", "Done."])
    install_llm_seam(monkeypatch, lambda: llm)
    ids = _start(client)
    chat = f"/api/sessions/{ids['session_id']}/creatures/{ids['agent_id']}/chat"
    assert client.post(chat, json={"message": "Look."}).status_code == 200
    assert "@garden/creatures/gardener: looks after the plants" in json.dumps(
        llm.call_log[-1]
    )
    client.delete(f"/api/sessions/active/{ids['session_id']}")

    # The author edits it in place: a link is never updated, and stays theirs.
    monkeypatch.setenv("EDITOR", editor_that_adds(tmp_path, "max_messages: 7\n"))
    kt("edit", "garden/creatures/gardener")
    config = source / "creatures" / "gardener" / "config.yaml"
    assert yaml.safe_load(config.read_text("utf-8"))["max_messages"] == 7
    assert "editable" in kt("update", "@garden")
    assert f"Its folder stays: {source.resolve()}" in kt("uninstall", "garden")
    assert _named(client, "/api/catalog/packages") == {}
    assert _named(client, "/api/catalog/creatures-scan") == {}
    assert config.is_file()


def test_a_kind_of_drive_from_a_package_works_in_a_server_that_runs(
    client, kt, tmp_path
):
    kt("install", "-e", str(_garden(tmp_path / "garden")))
    ids = _start(client)

    def drive() -> dict:
        return client.post(
            f"/api/sessions/{ids['session_id']}/drives",
            json={"kind": "harvest", "title": "apples", "spec": {"trees": 2}},
        )

    def row(name: str) -> dict:
        shown = client.get("/api/settings/drives").json()["registrations"]
        return next(one for one in shown if one["name"] == name)

    def save(registrations: dict) -> dict:
        now = client.get("/api/settings/drives/config").json()
        settings = {**now["settings"]}
        settings["registrations"] = {**settings["registrations"], **registrations}
        saved = client.put(
            "/api/settings/drives",
            json={"settings": settings, "expected_revision": now["revision"]},
        )
        assert saved.status_code == 200, saved.text
        stale = client.put(
            "/api/settings/drives",
            json={"settings": settings, "expected_revision": now["revision"]},
        )
        assert stale.status_code == 409
        # Windows cannot flush a folder, so there the promise is weaker.
        promise = "file_only" if os.name == "nt" else "full"
        assert saved.json()["durability"] == promise
        return client.post("/api/settings/drives/apply").json()

    # Offered, not loaded; a session cannot have one yet.
    offered = row("harvest")
    assert (offered["package"], offered["enabled"], offered["loaded"]) == (
        "garden",
        False,
        None,
    )
    assert drive().status_code == 422

    # Options that it does not know are said, and nothing changes.
    refused = save({"harvest": {"enabled": True, "options": {"box": 1}}})
    assert refused["result"] == "rejected" and "box" in refused["warnings"][0]
    assert row("harvest")["loaded"] is False
    assert drive().status_code == 422

    applied = save({"harvest": {"enabled": True, "options": {"basket": 9}}})
    assert applied["result"] == "applied_live", applied
    assert row("harvest")["effective_options"] == {"basket": 9}
    assert drive().status_code == 200
    assert "harvest" in kt("config", "drive", "registrations")
    changed = save({"harvest": {"enabled": True, "options": {"basket": 4}}})
    assert changed["result"] == "applied_live", changed
    assert changed["running_revision"] != applied["running_revision"]

    # A second package for the same kind: both rows say so, neither is hidden.
    other = {
        "name": "orchard",
        "drive_registrations": [
            {
                "name": "picking",
                "kind": "harvest",
                "module": "orchard_kit",
                "class": "Picking",
            },
            {"name": "nameless"},
        ],
    }
    _write(tmp_path / "orchard", {"kohaku.yaml": yaml.safe_dump(other)})
    kt("install", "-e", str(tmp_path / "orchard"))
    for name in ("harvest", "picking"):
        assert (
            row(name)["conflict"] and "orchard/picking" in row(name)["conflict_reason"]
        )
    assert not row("generic")["conflict"]


def test_a_package_from_git_is_updated_while_the_server_runs(client, kt, tmp_path):
    upstream = Tree(tmp_path / "upstream" / "garden.git")
    _garden(upstream.root)
    upstream.commit()
    copied = _garden(tmp_path / "copied")
    said = client.post(
        "/api/registry/install", json={"url": str(upstream.root.as_uri())}
    )
    assert said.json() == {
        "status": "installed",
        "name": "garden",
        "complete": True,
        "notes": [],
    }
    client.post("/api/registry/install", json={"url": str(copied), "name": "copy"})
    assert set(_named(client, "/api/catalog/creatures-scan")) == {"gardener"}

    # A new creature upstream is there after the update, without a restart.
    upstream.write(
        "kohaku.yaml",
        yaml.safe_dump({**MANIFEST, "creatures": ["gardener", "creatures/digger"]}),
    )
    upstream.write(
        "creatures/digger/config.yaml",
        "name: digger\nbase_config: '@tools/creatures/base'\n",
    )
    upstream.commit()
    updated = client.post("/api/registry/update-all").json()
    assert (updated["ok"], updated["updated"], updated["skipped"]) == (
        True,
        1,
        1,
    ), updated
    # Once more there is nothing new, and nobody is told of an update.
    again = client.post("/api/registry/update-all").json()
    assert (again["ok"], again["updated"], again["skipped"]) == (True, 0, 2), again
    assert client.post("/api/registry/garden/update").json()["status"] == "newest"
    scanned = _named(client, "/api/catalog/creatures-scan")
    assert scanned["digger"]["path"] == "@garden/creatures/digger"
    # What it is based on is not installed, and still it is listed.
    assert _named(client, "/api/catalog/packages")["digger"]["source"] == "garden"

    # What the user changed in it is kept beside the new version.
    update = "/api/registry/garden/update"
    own = client.get("/api/registry/garden/files/creatures/gardener/config.yaml").json()
    changed = {"content": own["content"] + "max_messages: 7\n"}
    file = "/api/registry/garden/files/creatures/gardener/config.yaml"
    assert client.put(file, json=changed).status_code == 200
    upstream.write("creatures/gardener/config.yaml", "name: other\n")
    upstream.commit()
    notes = client.post(update).json()["notes"]
    [note] = [one["text"] for one in notes if "yours is kept in" in one["text"]]
    assert client.get(file).json()["content"].strip() == "name: other"
    kept = Path(note.partition("yours is kept in ")[2])
    mine = (kept / "creatures" / "gardener" / "config.yaml").read_text(encoding="utf-8")
    assert mine.split() == changed["content"].split()

    # An upstream that is gone: the answer says it, the package stays.
    upstream.root.rename(tmp_path / "moved")
    assert client.post(update).status_code == 500
    assert "garden" in kt("update", "--all", ends=1)
    assert client.post("/api/registry/nobody/update").status_code == 500
    assert "digger" in _named(client, "/api/catalog/creatures-scan")

    gone = client.post("/api/registry/uninstall", json={"name": "garden"})
    assert gone.status_code == 200
    assert "digger" not in _named(client, "/api/catalog/creatures-scan")
