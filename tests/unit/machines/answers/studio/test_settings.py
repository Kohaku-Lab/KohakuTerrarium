"""Unit tests for :mod:`kohakuterrarium.machines.answers.studio.settings`.

Exercises the worker-side ``studio.settings`` adapter through the SAME node
client the host uses (:class:`_RemoteNodeDriveSettings`), so the full loop is
covered: node-client request -> adapter -> ``drive_settings`` module on the
(tmp) config home -> typed-error round-trip. The conftest isolates
``KT_CONFIG_DIR`` per test, so each save lands in its own file.
"""

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.studio.settings import StudioSettingsAdapter
from kohakuterrarium.studio.nodes import _RemoteNodeDriveSettings
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.errors import (
    DriveSettingsConflictError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium

pytestmark = pytest.mark.timeout(30)


class _FakeNode:
    def __init__(self, client_id="worker-1"):
        self.client_id = client_id
        self.registered = {}
        self.unregistered = []

    def register_app_extension(self, ns, handler):
        self.registered[ns] = handler

    def unregister_app_extension(self, ns):
        self.unregistered.append(ns)
        self.registered.pop(ns, None)


class _FakeSender:
    """Routes ``request(...)`` straight into the adapter's dispatcher."""

    def __init__(self, node: _FakeNode) -> None:
        self._node = node

    async def request(self, *, to_node, namespace, type, body, timeout):
        handler = self._node.registered[namespace]
        msg = AppMessage(
            namespace=namespace,
            type=type,
            body=body,
            sender_node="_host",
            request_id="r",
            in_reply_to=None,
        )
        return await handler(msg)


async def _wired():
    engine = Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )
    await engine.__aenter__()
    node = _FakeNode()
    StudioSettingsAdapter(engine, node)
    client = _RemoteNodeDriveSettings(_FakeSender(node), node.client_id)
    return engine, node, client


def _enabled_settings() -> dict:
    return {
        "schema_version": 1,
        "runtime": {"enabled": True},
        "registrations": {"generic": {"enabled": True, "options": {}}},
    }


class TestNodeSettingsFlow:

    async def test_the_drive_settings_of_a_worker_are_changed_from_the_host(self):
        engine, _node, client = await _wired()
        try:
            saved = await client.save(_enabled_settings())
            assert saved["ok"] is True and saved["revision"]
            got = await client.get()
            assert got["settings"]["runtime"]["enabled"] is True
            assert got["revision"] == saved["revision"]
            status = await client.status()
            names = {r["name"] for r in status["registrations"] if r.get("enabled")}
            assert "generic" in names
            with pytest.raises(DriveSettingsConflictError):
                await client.save(_enabled_settings(), expected_revision="deadbeef")
            with pytest.raises(DriveValidationError):
                await client.validate({"runtime": {"enabled": "yes-please"}})
            assert (await client.apply())["result"] == "restart_required"
        finally:
            await engine.shutdown()
