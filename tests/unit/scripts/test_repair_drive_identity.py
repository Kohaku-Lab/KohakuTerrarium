"""Explicit offline identity repair preserves lifecycle and rejects guesses."""

import sqlite3
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    save_manifest,
)
from kohakuterrarium.terrarium.drive.errors import DriveStorageError
from kohakuterrarium.terrarium.drive.repository.memory import MemoryDriveRepository
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.repository.repository import Mutation
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.store.store import (
    SqliteDriveRepository,
    open_drive_repository_readonly,
)

from tests.helpers.scripts import load_script

script = load_script("scripts/repair_drive_identity.py")

NEW, OLD = ActorRef("creature", "new"), ActorRef("creature", "old")


def manifest(tmp_path, ids=("new",)):
    return GraphManifest(
        "new-graph",
        tuple(
            ManifestCreature(
                creature_id=cid,
                name=cid,
                config_snapshot=pack_agent_config(AgentConfig(name=cid)),
                source_ref=None,
                pwd=str(tmp_path),
                is_privileged=False,
                parent_creature_id=None,
            )
            for cid in ids
        ),
        (),
        (),
        (),
    )


async def damaged(repo, scope="creature", status=DriveStatus.BLOCKED):
    """A blocked or paused Drive whose creature is gone."""
    actor = OLD
    record = await repo.create_drive(
        CreateDriveRequest(
            kind="goal",
            title="test",
            scope_type=scope,
            scope_id="old" if scope == "creature" else "old-graph",
            owner=actor,
            owner_scope="creature",
            created_by=actor,
            assignee_creature_id="old",
            spec={"objective": "test"},
        ),
        actor=actor,
        graph_id="old-graph",
        initial_status=status,
    )
    assignment = await repo.get_assignment(record.drive_id)
    async with repo.transaction() as txn:
        await txn.apply(
            Mutation(
                drives=[replace(record, status_reason="user decision")],
                assignments=[replace(assignment, assignment_state="orphaned")],
            )
        )
    return record


@pytest.fixture
async def broken(tmp_path):
    """A damaged Drive and a call that repairs it for the creature ``new``."""
    repo = MemoryDriveRepository()
    record = await damaged(repo)

    async def fix(ids=("new",), **options):
        given = {"drive_id": record.drive_id, "old_id": "old", "new_id": "new"}
        return await script.repair(repo, manifest(tmp_path, ids), **given, **options)

    return repo, record, fix


@pytest.mark.parametrize("scope", ["creature", "graph"])
@pytest.mark.parametrize("status", [DriveStatus.BLOCKED, DriveStatus.PAUSED])
async def test_a_repair_moves_the_drive_once_and_keeps_its_status(
    tmp_path, scope, status
):
    repo = MemoryDriveRepository()
    record = await damaged(repo, scope, status)

    async def fix(**options):
        given = {"drive_id": record.drive_id, "old_id": "old", "new_id": "new"}
        options = given | {"transfer_owner": True} | options
        return await script.repair(repo, manifest(tmp_path), **options)

    assert (await fix())["applied"] is False
    assert (await repo.get_assignment(record.drive_id)).assignee_creature_id == "old"
    with pytest.raises(ValueError, match="revision"):
        await fix(apply=True, expected_revision=0)
    result = await fix(apply=True, expected_revision=record.revision)
    assert result["applied"] is True
    current = await repo.get(record.drive_id)
    assert (current.status, current.status_reason) == (status, "user decision")
    assert (current.owner, current.created_by) == (NEW, OLD)
    assert current.origin_scope_id == record.origin_scope_id
    assert current.scope_id == ("new" if scope == "creature" else "new-graph")
    assert current.lifecycle_epoch == record.lifecycle_epoch + 1
    assert (await repo.get_assignment(record.drive_id)).assignment_state == "assigned"
    again = await fix(apply=True, expected_revision=record.revision)
    assert (again["changed"], again["applied"]) == (False, False)
    assert (await repo.get(record.drive_id)).revision == current.revision
    async with repo.transaction() as txn:
        audit = await txn.audit_for_drive(record.drive_id)
    assert len([a for a in audit if a.operation == "repair_identity"]) == 1


async def test_a_creature_that_lives_or_is_unknown_is_refused(broken):
    repo, record, fix = broken
    with pytest.raises(ValueError, match="old creature still exists"):
        await fix(("old", "new"))
    with pytest.raises(ValueError, match="target creature"):
        await fix(("same-name",))
    assert (await repo.get(record.drive_id)).revision == record.revision


async def test_the_owner_changes_only_when_asked(broken):
    repo, record, fix = broken
    await fix(apply=True, expected_revision=record.revision)
    assert (await repo.get(record.drive_id)).owner == OLD


async def test_offline_tool_backs_up_before_apply(tmp_path):
    path = tmp_path / "session.kohakutr"
    store = SessionStore(path)
    save_manifest(store, manifest(tmp_path))
    store.close(update_status=False)
    repo = SqliteDriveRepository(str(path) + ".drives")
    record = await damaged(repo)
    await repo.close()
    args = SimpleNamespace(
        session=path,
        drive_id=record.drive_id,
        old_creature_id="old",
        creature_id="new",
        transfer_owner=True,
        apply=False,
        expected_revision=None,
    )
    before = path.read_bytes(), (tmp_path / "session.kohakutr.drives").read_bytes()
    result = await script.run(args)
    assert result["changed"] is True
    assert before == (
        path.read_bytes(),
        (tmp_path / "session.kohakutr.drives").read_bytes(),
    )
    args.apply = True
    args.expected_revision = record.revision
    live = SessionStore(path, writer_lock=True)
    try:
        with pytest.raises(SessionLockedError):
            await script.run(args)
        assert not (tmp_path / "drive-repair-backups").exists()
    finally:
        live.close(update_status=False)
    result = await script.run(args)
    assert result["applied"] is True
    backups = list(
        (tmp_path / "drive-repair-backups").glob("*/session.kohakutr.drives")
    )
    assert len(backups) == 1
    saved = open_drive_repository_readonly(
        backups[0], session_path=backups[0].with_suffix("")
    )
    try:
        assert (await saved.get(record.drive_id)).owner == OLD
    finally:
        await saved.close()


@pytest.mark.parametrize(
    ("changed", "assigned"),
    [
        ({"status": DriveStatus.COMPLETED}, "old"),
        ({"owner": ActorRef("user", "someone-else")}, "old"),
        ({"scope_id": "another-creature"}, "old"),
        ({}, "other"),
    ],
    ids=["terminal", "owner", "scope", "assignee"],
)
async def test_a_drive_of_somebody_else_is_refused(broken, changed, assigned):
    repo, record, fix = broken
    assignment = await repo.get_assignment(record.drive_id)
    async with repo.transaction() as txn:
        await txn.apply(
            Mutation(
                drives=[replace(record, **changed)],
                assignments=[replace(assignment, assignee_creature_id=assigned)],
            )
        )
    with pytest.raises(ValueError):
        await fix(transfer_owner=True, apply=True, expected_revision=record.revision)
    assert (await repo.get(record.drive_id)).revision == record.revision


@pytest.mark.parametrize(
    "error",
    [
        sqlite3.DatabaseError("corrupt database"),
        DriveStorageError("unreadable sidecar"),
        SessionLockedError("session is in use"),
    ],
)
def test_main_reports_expected_storage_errors(monkeypatch, capsys, error):
    async def fail(args):
        raise error

    monkeypatch.setattr(script, "run", fail)
    options = "--session s --drive-id d --old-creature-id old --creature-id new"
    monkeypatch.setattr(sys, "argv", ["repair", *options.split()])
    with pytest.raises(SystemExit) as exited:
        script.main()
    assert exited.value.code == 1
    assert capsys.readouterr().err == f"{error}\n"


def test_backup_closes_reader_when_destination_cannot_open(tmp_path, monkeypatch):
    source = tmp_path / "source.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE sample (value TEXT)")
    connection.close()
    real_connect = sqlite3.connect
    readers = []

    def connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        readers.append(conn)
        return conn

    monkeypatch.setattr(script.sqlite3, "connect", connect)
    try:
        with pytest.raises(sqlite3.OperationalError):
            script.backup_database(source, tmp_path / "absent" / "backup.db")
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            readers[0].execute("SELECT 1")
    finally:
        for reader in readers:
            reader.close()
