"""Unit tests for ``packages/slots/ui.py`` — the ``ui:`` manifest slot."""

import dataclasses
import os
from pathlib import Path

import pytest
import yaml

try:
    import _winapi
except ImportError:
    _winapi = None

from kohakuterrarium.packages import locations
from kohakuterrarium.packages.install import install_package, uninstall_package
from kohakuterrarium.packages.slots import ui as ui_slot
from kohakuterrarium.packages.slots.ui import (
    DEFAULT_SDK_RANGE,
    get_package_ui,
    invalidate_ui_cache,
    list_package_ui,
    parse_ui_slot,
    resolve_ui_asset,
)


def _link_dir(link: Path, target: Path) -> None:
    """Make ``link`` an escaping directory link: a symlink, else a Windows junction."""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        if _winapi is None:
            pytest.skip("no directory link can be created here")
        _winapi.CreateJunction(str(target), str(link))


def _record(root: Path, ui, name: str = "pkg", **slots) -> dict:
    record = {
        "name": name,
        "version": "1.2.3",
        "path": str(root),
        "ui": ui,
        "plugins": [{"name": "qq_feed"}, {"name": "x"}],
        "tools": [{"name": "qq_send"}, {"name": "x"}],
        "triggers": [{"name": "qq"}],
    }
    record.update(slots)
    return record


def _pkg(tmp_path: Path, name: str = "pkg", files=("ui/index.js",)) -> Path:
    root = tmp_path / name
    for rel in files:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("export default () => {}\n", encoding="utf-8")
    (root / "ui").mkdir(parents=True, exist_ok=True)
    return root


def _slot(tmp_path: Path, ui: dict, name: str = "pkg"):
    return parse_ui_slot(_record(_pkg(tmp_path, name), ui, name))


def _one(tmp_path: Path, contribution: dict, **block):
    """The slot of a package that contributes only this."""
    contribution = {"id": "x", **contribution}
    return _slot(
        tmp_path, {"entry": "ui/index.js", "contributes": [contribution], **block}
    )


OVERLAY = {
    "anchor": "bottom-right",
    "surface": "app",
    "width": 320,
    "height": 240,
    "draggable": True,
    "resizable": False,
    "clickThrough": False,
    "defaultVisible": True,
    "alwaysOnTop": True,
}
OWN_OVERLAY = {
    "anchor": "top-left",
    "surface": "window",
    "width": 100,
    "height": 50,
    "draggable": False,
    "resizable": True,
    "clickThrough": True,
    "defaultVisible": False,
    "alwaysOnTop": False,
    "startupGroup": "pet",
    "startupFallback": True,
    "windowReady": True,
    "contentPlacement": True,
}
FOOTER = {"position": "footer", "maxHeight": 120, "roles": ["assistant"]}
HEADER = {"position": "header", "maxHeight": 40, "roles": ["assistant", "tool"]}


@pytest.mark.parametrize(
    "contribution, shown",
    [
        (
            {"kind": "settings", "label": "Bot"},
            {"owner": "package:pkg", "label": "Bot"},
        ),
        ({"kind": "tab", "owner": "package"}, {"owner": "package:pkg", "renderer": ""}),
        # an option of another kind is empty, not left out
        (
            {"kind": "tab"},
            {
                "overlay": {},
                "status": {},
                "decorator": {},
                "action": {},
                "shortcut": "",
                "dock": False,
            },
        ),
        ({"kind": "tool-renderer", "owner": "tool:qq_send"}, {"owner": "tool:qq_send"}),
        ({"kind": "trigger-renderer", "owner": "trigger:qq"}, {"owner": "trigger:qq"}),
        (
            {"kind": "widget", "owner": "tool:qq_send", "renderer": "pkg.board"},
            {"renderer": "pkg.board"},
        ),
        (
            {"kind": "message-renderer", "renderer": "pkg.poll"},
            {"renderer": "pkg.poll", "owner": "package:pkg"},
        ),
        (
            {
                "kind": "message-renderer",
                "renderer": "pkg.p",
                "owner": "plugin:qq_feed",
            },
            {"owner": "plugin:qq_feed"},
        ),
        ({"kind": "tray-item", "label": "Pause"}, {"owner": "package:pkg"}),
        ({"kind": "notification-channel"}, {"owner": "package:pkg"}),
        (
            {"kind": "voice-recognizer", "label": "TinyASR"},
            {"owner": "package:pkg", "label": "TinyASR"},
        ),
        ({"kind": "overlay"}, {"overlay": OVERLAY}),
        ({"kind": "overlay", **OWN_OVERLAY}, {"overlay": OWN_OVERLAY}),
        ({"kind": "command"}, {"shortcut": "", "keywords": ""}),
        (
            {"kind": "command", "shortcut": "Ctrl+Alt+P", "keywords": "cat desk"},
            {"shortcut": "Ctrl+Alt+P", "keywords": "cat desk"},
        ),
        ({"kind": "status-item"}, {"status": {"side": "right", "maxWidth": 160}}),
        (
            {"kind": "status-item", "side": "left", "maxWidth": 80, "order": 5},
            {"status": {"side": "left", "maxWidth": 80}, "order": 5},
        ),
        (
            {"kind": "file-view", "patterns": ["*.csv", "*.tar.gz"]},
            {"fileView": {"patterns": ["*.csv", "*.tar.gz"], "defaultView": False}},
        ),
        (
            {"kind": "file-view", "patterns": ["Makefile"], "defaultView": True},
            {"fileView": {"patterns": ["Makefile"], "defaultView": True}},
        ),
        (
            {"kind": "graph-badge"},
            {"graph": {"nodes": ["creature", "channel", "group"]}},
        ),
        (
            {"kind": "graph-panel", "nodes": ["channel", "group"]},
            {"graph": {"nodes": ["channel", "group"]}},
        ),
        ({"kind": "panel", "owner": "plugin:qq_feed"}, {"dock": False}),
        ({"kind": "panel", "owner": "plugin:qq_feed", "dock": True}, {"dock": True}),
        ({"kind": "message-decorator"}, {"decorator": FOOTER}),
        ({"kind": "message-decorator", **HEADER}, {"decorator": HEADER}),
        (
            {"kind": "action", "targets": ["message", "tab"]},
            {"action": {"targets": ["message", "tab"], "roles": ["assistant"]}},
        ),
        (
            {"kind": "action", "targets": ["message"], "roles": ["user", "tool"]},
            {"action": {"targets": ["message"], "roles": ["user", "tool"]}},
        ),
        (
            {"kind": "action", "targets": ["composer", "file"]},
            {"action": {"targets": ["composer", "file"]}},
        ),
    ],
)
def test_what_the_page_is_told_of_a_contribution(tmp_path, contribution, shown):
    slot = _one(tmp_path, contribution)
    assert slot.error == ""
    [told] = slot.to_dict()["contributes"]
    assert {key: told[key] for key in shown} == shown


@pytest.mark.parametrize(
    "contribution, message",
    [
        ({"kind": "tray-item", "id": "x", "owner": "plugin:qq_feed"}, "owned by"),
        (
            {"kind": "notification-channel", "id": "x", "owner": "plugin:qq_feed"},
            "owned by",
        ),
        (
            {"kind": "voice-recognizer", "id": "x", "owner": "plugin:qq_feed"},
            "must be owned by",
        ),
        (
            {"kind": "voice-recognizer", "id": "x", "isolation": "frame"},
            "must be inline",
        ),
        ({"kind": "panel", "id": "c", "owner": "plugin:undeclared"}, "not declare"),
        ({"kind": "tool-renderer", "id": "c", "owner": "tool:other"}, "not declare"),
        ({"kind": "trigger-renderer", "id": "c", "owner": "trigger:o"}, "not declare"),
        ({"kind": "tab", "isolation": "frame"}, "frame is required"),
        ({"kind": "message-renderer", "id": "p"}, "renderer must be a dotted id"),
        ({"kind": "message-renderer", "id": "p", "renderer": "json"}, "dotted id"),
        (
            {"kind": "message-renderer", "id": "p", "renderer": "kt.poll"},
            "reserved prefix",
        ),
        (
            {"kind": "message-renderer", "id": "p", "renderer": "mcp.poll"},
            "reserved prefix",
        ),
        ({"kind": "file-view", "id": "v"}, "patterns must be"),
        ({"kind": "file-view", "id": "v", "patterns": []}, "patterns must be"),
        ({"kind": "file-view", "id": "v", "patterns": "*.csv"}, "patterns must be"),
        ({"kind": "file-view", "id": "v", "patterns": ["*"]}, "patterns must be"),
        ({"kind": "file-view", "id": "v", "patterns": ["a/b.csv"]}, "patterns must"),
        ({"kind": "file-view", "id": "v", "patterns": ["**/*.csv"]}, "patterns must"),
        ({"kind": "file-view", "id": "v", "patterns": ["*.c", "*.c"]}, "distinct"),
        (
            {"kind": "file-view", "id": "v", "patterns": ["*.c"], "defaultView": 1},
            "defaultView must",
        ),
        (
            {"kind": "file-view", "id": "v", "patterns": ["*.c"], "owner": "plugin:x"},
            "owned by",
        ),
        ({"kind": "tab", "id": "t", "patterns": ["*.c"]}, "only valid on a file-view"),
        ({"kind": "tab", "id": "t", "defaultView": True}, "only valid on a file-view"),
        ({"kind": "graph-badge", "id": "g", "nodes": ["edge"]}, "nodes must"),
        ({"kind": "graph-badge", "id": "g", "nodes": []}, "nodes must"),
        ({"kind": "graph-panel", "id": "g", "owner": "plugin:x"}, "owned by"),
        ({"kind": "tab", "id": "t", "nodes": ["creature"]}, "only valid on a graph"),
        (
            {"kind": "panel", "id": "p", "owner": "plugin:qq_feed", "dock": "yes"},
            "dock must be true or false",
        ),
        ({"kind": "tab", "id": "t", "dock": True}, "only valid on a panel"),
        ({"kind": "message-decorator", "id": "d", "owner": "plugin:x"}, "owned by"),
        ({"kind": "message-decorator", "id": "d", "position": "side"}, "position"),
        ({"kind": "message-decorator", "id": "d", "maxHeight": 4}, "maxHeight"),
        ({"kind": "message-decorator", "id": "d", "maxHeight": 9000}, "maxHeight"),
        ({"kind": "message-decorator", "id": "d", "roles": ["robot"]}, "roles must"),
        ({"kind": "message-decorator", "id": "d", "roles": []}, "roles must"),
        ({"kind": "message-decorator", "id": "d", "targets": ["tab"]}, "only valid"),
        ({"kind": "tab", "id": "t", "position": "header"}, "only valid on a"),
        ({"kind": "tab", "id": "t", "roles": ["user"]}, "only valid on an action"),
        ({"kind": "action", "id": "a"}, "targets must be a non-empty list"),
        ({"kind": "action", "id": "a", "targets": []}, "targets must be"),
        ({"kind": "action", "id": "a", "targets": "tab"}, "targets must be"),
        ({"kind": "action", "id": "a", "targets": ["sky"]}, "distinct values"),
        ({"kind": "action", "id": "a", "targets": ["tab", "tab"]}, "distinct"),
        (
            {"kind": "action", "id": "a", "targets": ["tab"], "roles": ["user"]},
            "needs the message target",
        ),
        (
            {"kind": "action", "id": "a", "targets": ["message"], "roles": ["robot"]},
            "roles must hold",
        ),
        (
            {"kind": "action", "id": "a", "targets": ["tab"], "owner": "plugin:x"},
            "owned by",
        ),
        ({"kind": "tab", "id": "t", "targets": ["tab"]}, "only valid on an action"),
        ({"kind": "status-item", "id": "s", "owner": "plugin:x"}, "owned by"),
        ({"kind": "status-item", "id": "s", "side": "middle"}, "side"),
        ({"kind": "status-item", "id": "s", "maxWidth": 8}, "maxWidth"),
        ({"kind": "status-item", "id": "s", "maxWidth": 4000}, "maxWidth"),
        ({"kind": "status-item", "id": "s", "maxWidth": True}, "maxWidth"),
        ({"kind": "tab", "id": "t", "side": "left"}, "only valid on a status-item"),
        ({"kind": "panel", "id": "p"}, "owner is required"),
        ({"kind": "panel", "id": "p", "owner": "package"}, "owner is required"),
        ({"kind": "settings", "id": "s", "owner": "plugin:x"}, "must be owned by"),
        ({"kind": "tool-renderer", "id": "r", "owner": "plugin:x"}, "owned by"),
        ({"kind": "settings", "id": "s", "owner": "package:other"}, "another"),
        ({"kind": "panel", "id": "p", "owner": "gadget:x"}, "<kind>:<name>"),
        ({"kind": "bogus", "id": "x"}, "kind must be one of"),
        ({"kind": "tab", "id": "Bad Id"}, "id must match"),
        ({"kind": "tab", "id": "t", "isolation": "shadow"}, "isolation"),
        ({"kind": "tab", "id": "t", "minDensity": "huge"}, "minDensity"),
        ({"kind": "tab", "id": "t", "order": "1"}, "order"),
        ({"kind": "widget", "id": "w"}, "renderer must be a dotted id"),
        ({"kind": "widget", "id": "w", "renderer": "board"}, "dotted id"),
        ({"kind": "widget", "id": "w", "renderer": "kt.app"}, "reserved prefix"),
        ({"kind": "widget", "id": "w", "renderer": "mcp.app"}, "reserved prefix"),
        ({"kind": "tab", "id": "t", "renderer": "pkg.x"}, "only valid on a widget"),
        ({"kind": "overlay", "id": "o", "owner": "plugin:x"}, "owned by"),
        ({"kind": "overlay", "id": "o", "anchor": "middle"}, "anchor"),
        ({"kind": "command", "id": "c", "owner": "plugin:x"}, "owned by"),
        ({"kind": "command", "id": "c", "shortcut": "P"}, "shortcut must look like"),
        ({"kind": "command", "id": "c", "shortcut": "Shift+P"}, "Ctrl, Alt or Meta"),
        ({"kind": "command", "id": "c", "shortcut": "Ctrl+Ctrl+P"}, "shortcut must"),
        ({"kind": "command", "id": "c", "shortcut": "Ctrl+Enter"}, "shortcut must"),
        ({"kind": "command", "id": "c", "shortcut": 5}, "shortcut must"),
        ({"kind": "command", "id": "c", "keywords": ["a"]}, "keywords must"),
        ({"kind": "tab", "id": "t", "shortcut": "Ctrl+P"}, "only valid on a command"),
        ({"kind": "tab", "id": "t", "keywords": "x"}, "only valid on a command"),
        ({"kind": "overlay", "id": "o", "surface": "tab"}, "surface"),
        ({"kind": "overlay", "id": "o", "windowReady": "yes"}, "windowReady"),
        ({"kind": "overlay", "id": "o", "contentPlacement": 1}, "contentPlacement"),
        ({"kind": "tab", "id": "o", "windowReady": True}, "only valid"),
        ({"kind": "overlay", "id": "o", "alwaysOnTop": 1}, "alwaysOnTop"),
        ({"kind": "overlay", "id": "o", "startupGroup": "../pet"}, "startupGroup"),
        ({"kind": "overlay", "id": "o", "startupFallback": True}, "startupFallback"),
        (
            {"kind": "overlay", "id": "o", "startupGroup": "pet", "startupFallback": 1},
            "startupFallback",
        ),
        ({"kind": "tab", "id": "o", "startupGroup": "pet"}, "only valid"),
        ({"kind": "overlay", "id": "o", "width": 0}, "width"),
        ({"kind": "overlay", "id": "o", "height": True}, "height"),
        ({"kind": "overlay", "id": "o", "draggable": "yes"}, "draggable"),
        ({"kind": "tab", "id": "t", "anchor": "center"}, "only valid on an overlay"),
    ],
)
def test_a_bad_contribution_turns_the_whole_package_off(
    tmp_path, contribution, message
):
    slot = _one(tmp_path, contribution)
    assert message in slot.error
    assert slot.contributions == ()


FRAME = {"kind": "tab", "id": "t", "isolation": "frame"}


@pytest.mark.parametrize(
    "ui, message",
    [
        ({"entry": "../evil.js"}, "without '..'"),
        ({"entry": "/abs/index.js"}, "without '..'"),
        ({"entry": "src/index.js"}, "under the UI root"),
        ({"root": "missing"}, "does not exist"),
        ({"sdk": "latest"}, "not a valid version range"),
        ({"sdk": ">=1,"}, "not a valid version range"),
        ({"sdk": "v1"}, "not a valid version range"),
        ({"api": "no-colon"}, "dotted.module:attribute"),
        ({"handler": "a.b"}, "dotted.module:attribute"),
        ({"styles": "ui/a.css"}, "list of paths"),
        ({"i18n": ["en"]}, "locale -> path"),
        ({"contributes": [{"kind": "tab", "id": "t"}]}, "entry is required"),
        (
            {"contributes": [{"kind": "voice-recognizer", "id": "ear"}]},
            "entry is required",
        ),
        (
            {
                "entry": "ui/index.js",
                "contributes": [{"kind": k, "id": "t"} for k in ("tab", "rail")],
            },
            "declared twice",
        ),
        ({"frame": "../x.html", "contributes": [FRAME]}, "frame"),
        ({"frame": "/abs.html", "contributes": [FRAME]}, "frame"),
        ({"frame": "other/frame.html", "contributes": [FRAME]}, "frame"),
        ({"frame": 5, "contributes": [FRAME]}, "frame"),
        (["x"], "mapping"),
    ],
)
def test_a_bad_block(tmp_path, ui, message):
    assert message in _slot(tmp_path, ui).error


def test_a_whole_block(tmp_path):
    slot = _slot(
        tmp_path,
        {
            "entry": "ui/index.js",
            "styles": ["ui/style.css"],
            "handler": "pkg_mod.ui:Handler",
            "api": "pkg_mod.api:router",
            "i18n": {"en": "ui/en.json"},
        },
    )
    assert slot.error == "" and slot.sdk == DEFAULT_SDK_RANGE
    assert (slot.entry, slot.styles) == ("index.js", ("style.css",))
    assert slot.i18n == {"en": "en.json"}
    told = slot.to_dict()
    assert told["has_api"] is told["has_handler"] is True
    for sdk in (">=1,<2", "^1.2", "1.0.0"):
        assert _slot(tmp_path, {"entry": "ui/index.js", "sdk": sdk}).error == ""
    # a page in a frame needs no module
    framed = _slot(tmp_path, {"frame": "ui/frame.html", "contributes": [FRAME]})
    assert (framed.error, framed.frame, framed.entry) == ("", "frame.html", "")
    for nothing in ({}, None):
        assert _slot(tmp_path, nothing) is None


class TestAssets:
    def test_resolve_stays_inside_ui_root(self, tmp_path):
        root = _pkg(tmp_path, files=("ui/index.js", "ui/sub/a.js", "secret.py"))
        slot = parse_ui_slot(_record(root, {"entry": "ui/index.js"}))
        assert resolve_ui_asset(slot, "sub/a.js") == (root / "ui/sub/a.js").resolve()
        assert resolve_ui_asset(slot, "../secret.py") is None
        assert resolve_ui_asset(slot, "/etc/passwd") is None
        assert resolve_ui_asset(slot, "missing.js") is None
        assert resolve_ui_asset(slot, "") is None

    def test_symlink_out_of_root_is_refused(self, tmp_path):
        root = _pkg(tmp_path, files=("ui/index.js",))
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "secret.py").write_text("secret")
        _link_dir(root / "ui" / "escape", outside)
        slot = parse_ui_slot(_record(root, {"entry": "ui/index.js"}))
        assert (root / "ui" / "escape" / "secret.py").is_file()
        assert resolve_ui_asset(slot, "escape/secret.py") is None

    def test_invalid_slot_serves_nothing(self, tmp_path):
        root = _pkg(tmp_path)
        slot = parse_ui_slot(_record(root, {"entry": "../x.js"}))
        assert resolve_ui_asset(slot, "index.js") is None


class TestListing:
    def _install(self, packages: Path, name: str, ui: dict) -> None:
        root = packages / name
        (root / "ui").mkdir(parents=True)
        (root / "ui" / "index.js").write_text("export default () => {}\n")
        (root / "kohaku.yaml").write_text(
            yaml.safe_dump({"name": name, "version": "0.1", "ui": ui})
        )

    def test_lists_installed_ui_and_refreshes_on_manifest_change(
        self, tmp_path, monkeypatch
    ):
        packages = tmp_path / "pkgs"
        packages.mkdir()
        monkeypatch.setattr(locations, "PACKAGES_DIR", packages)
        invalidate_ui_cache()
        self._install(packages, "alpha", {"entry": "ui/index.js"})
        self._install(packages, "beta", {"entry": "../bad.js"})
        (packages / "plain").mkdir()
        (packages / "plain" / "kohaku.yaml").write_text("name: plain\n")

        slots = {s.package: s for s in list_package_ui()}
        assert set(slots) == {"alpha", "beta"}
        assert slots["alpha"].error == "" and slots["beta"].error
        first = get_package_ui("alpha")
        assert get_package_ui("alpha") is first
        assert get_package_ui("plain") is None

        manifest = packages / "alpha" / "kohaku.yaml"
        manifest.write_text(
            yaml.safe_dump(
                {
                    "name": "alpha",
                    "ui": {
                        "entry": "ui/index.js",
                        "contributes": [{"kind": "tab", "id": "t"}],
                    },
                }
            )
        )
        stat = manifest.stat()
        os.utime(manifest, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))
        # Edits are seen once the cache window ends (or on explicit invalidation).
        invalidate_ui_cache()
        refreshed = get_package_ui("alpha")
        assert refreshed is not first
        assert [c.id for c in refreshed.contributions] == ["t"]
        assert refreshed.fingerprint != first.fingerprint
        assert get_package_ui("beta").fingerprint == slots["beta"].fingerprint

    def test_scan_is_cached_within_the_window_and_install_invalidates(
        self, tmp_path, monkeypatch
    ):
        packages = tmp_path / "pkgs"
        packages.mkdir()
        monkeypatch.setattr(locations, "PACKAGES_DIR", packages)
        invalidate_ui_cache()
        calls = []
        real = ui_slot.packages_fingerprint
        monkeypatch.setattr(
            ui_slot, "packages_fingerprint", lambda: calls.append(1) or real()
        )
        clock = [100.0]
        monkeypatch.setattr(ui_slot.time, "monotonic", lambda: clock[0])
        list_package_ui()
        list_package_ui()
        assert len(calls) == 1
        clock[0] += ui_slot.SCAN_WINDOW_SECONDS + 0.1
        list_package_ui()
        assert len(calls) == 2

        src = tmp_path / "src" / "gamma"
        (src / "ui").mkdir(parents=True)
        (src / "ui" / "index.js").write_text("export default () => {}\n")
        (src / "kohaku.yaml").write_text(
            yaml.safe_dump({"name": "gamma", "ui": {"entry": "ui/index.js"}})
        )
        install_package(str(src))
        assert get_package_ui("gamma") is not None
        uninstall_package("gamma")
        assert get_package_ui("gamma") is None


class TestSafety:
    def test_ui_root_symlinked_outside_the_package_is_refused(self, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "index.js").write_text("export default () => {}\n")
        (outside / "passwd").write_text("root:x")
        root = tmp_path / "pkg"
        root.mkdir()
        _link_dir(root / "ui", outside)
        slot = parse_ui_slot(_record(root, {"entry": "ui/index.js"}))
        assert "outside the package" in slot.error
        assert resolve_ui_asset(slot, "index.js") is None
        # Even a slot built by hand cannot serve from a root outside the package.
        forged = dataclasses.replace(slot, error="")
        assert resolve_ui_asset(forged, "passwd") is None

    def test_declared_owner_matches_manifest_slot_entries(self, tmp_path):
        root = _pkg(tmp_path)
        ui = {
            "entry": "ui/index.js",
            "contributes": [{"kind": "panel", "id": "p", "owner": "plugin:mine"}],
        }
        ok = parse_ui_slot(_record(root, ui, plugins=["mine"]))
        assert ok.error == ""
        bad = parse_ui_slot(_record(root, ui, plugins=[{"name": "other"}]))
        assert "does not declare plugin 'mine'" in bad.error
