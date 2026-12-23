"""Unit tests: the managing adapters of a worker serve the host only.

What the host passes on between workers is tested in ``trust/``.
"""

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.adapters.studio.settings import StudioSettingsAdapter
from kohakuterrarium.laboratory.adapters.terrarium.runtime_drive import (
    handle_drive_request,
)
from kohakuterrarium.studio.identity.drive_settings import settings as _ds
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.wire import pack_create_request
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import _FakeAgent

pytestmark = pytest.mark.timeout(30)

OPS = ActorRef("service", "ops")


class _FakeNode:
    def __init__(self, client_id="worker-1"):
        self.client_id = client_id
        self.registered = {}

    def register_app_extension(self, ns, handler):
        self.registered[ns] = handler

    def unregister_app_extension(self, ns):
        self.registered.pop(ns, None)


def _msg(namespace, type_, body, *, sender):
    return AppMessage(
        namespace=namespace,
        type=type_,
        body=body,
        sender_node=sender,
        request_id="r",
        in_reply_to=None,
    )


async def _drive_service():
    engine = Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )
    await engine.__aenter__()
    root = Creature(
        creature_id="root",
        name="root",
        agent=_FakeAgent(name="root"),
        is_privileged=True,
    )
    await engine.add_creature(root)
    return LocalTerrariumService(engine), engine, root.graph_id


def _create_body(gid, *, actor="service:mallory"):
    req = CreateDriveRequest(
        kind="generic",
        title="forged",
        scope_type="graph",
        scope_id=gid,
        owner=ActorRef.parse(actor),
        owner_scope="service",
        created_by=ActorRef.parse(actor),
        spec={},
    )
    return {
        "request": pack_create_request(req),
        "graph_id": gid,
        "actor": actor,
        "is_privileged": True,
    }


# ---------------------------------------------------------------------------
# worker-side: reject non-host origin
# ---------------------------------------------------------------------------


async def test_drive_runtime_rejects_peer_sender():
    service, engine, gid = await _drive_service()
    try:
        peer = _msg(
            "terrarium.runtime", "drive_create", _create_body(gid), sender="worker-2"
        )
        resp = await handle_drive_request(service, peer)
        assert "error" in resp  # rejected, not a view

        # No drive was created — the forged control-plane write did nothing.
        views = await service.list_drives(actor=OPS, graph_id=gid, is_privileged=True)
        assert views == ()

        # The legitimate host-originated path still works.
        ok = await handle_drive_request(
            service,
            _msg(
                "terrarium.runtime",
                "drive_create",
                _create_body(gid),
                sender=HOST_NODE_ID,
            ),
        )
        assert "view" in ok
    finally:
        await engine.shutdown()


async def test_studio_settings_rejects_peer_sender(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    engine = Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )
    await engine.__aenter__()
    try:
        baseline = _ds.load_settings()
        node = _FakeNode()
        StudioSettingsAdapter(engine, node)
        handler = node.registered["studio.settings"]
        settings = {
            "schema_version": 1,
            "runtime": {"enabled": True},
            "registrations": {"generic": {"enabled": True}},
        }
        peer = _msg(
            "studio.settings",
            "drive_save",
            {"settings": settings, "expected_revision": None},
            sender="worker-2",
        )
        resp = await handler(peer)
        assert "error" in resp  # rejected

        # The rejected request did not alter the initialized default settings.
        status = _ds.settings_status("worker-1")
        assert status["settings_revision"] == baseline.revision
        assert status["runtime"]["enabled"] is True
        assert {row["name"] for row in status["registrations"] if row["enabled"]} == {
            "generic",
            "goal",
        }
    finally:
        await engine.shutdown()
