"""Drives over HTTP: who may see and change one, and only through its own session."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.answers.errors import drive_error_handler
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2 import drives
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.drive.errors import DriveError
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
    GenericDriveRegistration,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


class _Approved(GenericDriveRegistration):
    """A kind whose end waits for somebody's yes."""

    name = kind = "verified"

    def descriptor(self) -> DriveRegistrationDescriptor:
        return DriveRegistrationDescriptor(
            name=self.name,
            kind=self.kind,
            schema_version=1,
            required_roles=frozenset({"spec", "transition", "readiness"}),
            optional_roles=frozenset({"projection", "verifier", "prompt"}),
            verifier_mode="actor",
        )


def _user(role: str, number: int) -> User:
    return User(
        id=number,
        username=role,
        role=role,
        is_active=True,
        created_at="2026-01-01",
        last_login_at=None,
    )


async def _json(asked, status=200):
    answer = await asked
    assert answer.status_code == status, answer.text
    return answer.json()


@pytest.fixture
async def two():
    """Two sessions, ``here`` and ``there``; ``ask`` as the user in ``who``."""
    engine = Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=[GenericDriveRegistration(), _Approved()],
    )
    async with engine:
        made = await TestTerrariumBuilder().with_creature("a").build()
        agents = [made.get_creature("a")]
        other = await TestTerrariumBuilder().with_creature("b").build()
        agents.append(other.get_creature("b"))
        places = []
        for creature in agents:
            creature.is_privileged = True
            places.append((await engine.add_creature(creature)).graph_id)
        app = FastAPI()
        app.add_exception_handler(DriveError, drive_error_handler)
        app.state.auth_config = AuthConfig(multi_user="off")
        app.include_router(drives.router)
        app.dependency_overrides[get_service] = lambda: LocalTerrariumService(engine)
        one = SimpleNamespace(who=None, app=app, here=places[0], there=places[1])
        app.dependency_overrides[get_optional_user] = lambda: one.who
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            one.http = http
            yield one


async def test_a_drive_from_its_making_to_its_end(two):
    http, url = two.http, f"/{two.here}/drives"
    # Who made it is who is logged in, whatever the body says.
    made = await _json(
        http.post(
            url,
            json={
                "kind": "generic",
                "title": "watch",
                "spec": {"instruction": "monitor"},
                "created_by": "user:evil",
            },
        )
    )
    one = f"{url}/{made['drive_id']}"
    assert made["created_by"] == "user:local"
    assert (await _json(http.get(one)))["spec"] == {"instruction": "monitor"}
    [row] = (await _json(http.get(url)))["drives"]
    assert "spec" not in row and "presentation" not in row

    new = {"expected_revision": made["revision"], "title": "watch it"}
    changed = await _json(http.patch(one, json=new))
    assert changed["title"] == "watch it"
    await _json(http.patch(one, json={**new, "title": "late"}), 409)
    revision = {"expected_revision": changed["revision"]}

    given = await _json(
        http.post(f"{one}/assign", json={"assignee_creature_id": "a", **revision})
    )
    assert given["assignee_creature_id"] == "a"
    revision = {"expected_revision": given["revision"]}
    taken = await _json(http.post(f"{one}/unassign", json=revision))
    assert not taken["assignee_creature_id"]
    revision = {"expected_revision": taken["revision"]}
    woken = await _json(http.post(f"{one}/wake", json=revision))
    assert woken["drive_id"] == made["drive_id"]

    said = {"summary": "halfway", "evidence": {"pct": 50}}
    await _json(http.post(f"{one}/progress", json=said))
    [step] = (await _json(http.get(f"{one}/progress")))["progress"]
    assert (step["summary"], step["evidence"]) == ("halfway", {"pct": 50})
    audit = (await _json(http.get(f"{one}/audit")))["audit"]
    assert audit and {line["drive_id"] for line in audit} == {made["drive_id"]}

    ended = await _json(
        http.post(f"{one}/propose", json={"target_status": "completed"})
    )
    assert ended["status"] == "completed"
    again = {"target_status": "active", "expected_revision": ended["revision"]}
    await _json(http.post(f"{one}/transition", json=again), 422)
    await _json(http.get(f"{url}/ghost"), 404)


async def test_a_drive_is_reached_through_its_own_session_only(two):
    http = two.http
    body = {"kind": "verified", "title": "mine"}
    mine = await _json(http.post(f"/{two.here}/drives", json=body))
    other = await _json(http.post(f"/{two.there}/drives", json=body))
    here, there = (f"/{g}/drives/{mine['drive_id']}" for g in (two.here, two.there))
    pending = await _json(
        http.post(f"{here}/propose", json={"target_status": "completed"})
    )
    assert pending["pending"]
    proposal = {"proposal_id": pending["proposal_id"]}

    for part in ("", "/progress", "/deliveries", "/audit"):
        await _json(http.get(there + part), 404)
    revision = {"expected_revision": mine["revision"]}
    await _json(http.patch(there, json={"title": "hijacked", **revision}), 404)
    for change, more in (
        ("transition", {"target_status": "paused", **revision}),
        ("wake", revision),
        ("approve", proposal),
    ):
        await _json(http.post(f"{there}/{change}", json=more), 404)
    # Nor with the proposal of this one given for a drive of that session.
    own = f"/{two.there}/drives/{other['drive_id']}"
    await _json(http.post(f"{own}/approve", json=proposal), 404)

    assert (await _json(http.get(here)))["title"] == "mine"
    ended = await _json(http.post(f"{here}/approve", json=proposal))
    assert ended["status"] == "completed"


async def test_what_a_stranger_sees_and_who_may_make_one(two):
    body = {"kind": "generic", "title": "t", "spec": {"instruction": "x"}}
    url = f"/{two.here}/drives"
    two.app.state.auth_config = AuthConfig(multi_user="optional")
    # Whoever is logged in has an engine of their own and is its operator.
    two.who = _user("user", 42)
    made = await _json(two.http.post(url, json=body))
    assert made["created_by"] == "user:42"
    one = f"{url}/{made['drive_id']}"
    await _json(two.http.post("/no-such-session/drives", json=body), 404)
    # Nobody logged in is the operator only on a server without accounts.
    two.who = None
    await _json(two.http.post(url, json=body), 403)
    for part in ("progress", "deliveries", "audit"):
        await _json(two.http.get(f"{one}/{part}"), 403)
    seen = await two.http.get(one)
    assert seen.status_code == 403 or "spec" not in seen.json()


async def test_a_session_without_drives_has_none(two):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    two.app.dependency_overrides[get_service] = lambda: LocalTerrariumService(engine)
    try:
        session = engine.get_creature("alice").graph_id
        assert await _json(two.http.get(f"/{session}/drives")) == {"drives": []}
    finally:
        await engine.shutdown()
