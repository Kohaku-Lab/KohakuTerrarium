"""Which changes of its packages a machine takes from another."""

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.studio import catalog as mod
from kohakuterrarium.machines.answers.studio.catalog import StudioCatalogAdapter
from kohakuterrarium.studio.catalog.packages.packages import Installed


class _FakeNode:
    def register_app_extension(self, ns, handler):
        self.handler = handler


async def _ask(type_, body, *, is_host=False):
    node = _FakeNode()
    StudioCatalogAdapter(node, is_host=is_host)
    message = AppMessage(
        namespace=StudioCatalogAdapter.NAMESPACE,
        type=type_,
        body=body,
        sender_node="ctrl",
        request_id=None,
        in_reply_to=None,
    )
    return await node.handler(message)


@pytest.mark.parametrize("type_", ["install", "uninstall", "update"])
async def test_nobody_changes_the_packages_of_the_host(type_):
    out = await _ask(type_, {"source": "git://x", "name": "p"}, is_host=True)
    assert out["error"]["kind"] == "denied"


@pytest.mark.parametrize(
    "type_, body",
    [("install", {"source": "x", "name": 42}), ("uninstall", {}), ("update", {})],
)
async def test_a_change_without_a_right_name_is_refused(type_, body):
    assert (await _ask(type_, body))["error"]["kind"] == "invalid"


async def test_a_worker_without_packages_has_nobody_to_ask_what_is_newer():
    assert await _ask("look", {}) == {"news": False}


async def test_a_worker_installs_as_it_was_asked(monkeypatch):
    def install(source, *, editable, name):
        return Installed(f"{source} {editable} {name}", complete=False)

    monkeypatch.setattr(mod, "install_and_tell", install)
    out = await _ask("install", {"source": "git://x", "editable": True})
    assert out == {"installed": "git://x True None", "complete": False, "notes": []}
