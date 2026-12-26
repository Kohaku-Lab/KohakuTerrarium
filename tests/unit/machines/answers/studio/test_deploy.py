"""A creature's folder that is sent to a machine: which names it takes, and half of it."""

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.studio.deploy import StudioDeployAdapter
from kohakuterrarium.machines.answers.terrarium import files as files_mod
from tests.unit.machines.files.file_mutation_enrollment_helpers import (
    b64,
    make_files_adapter,
    sha,
)


@pytest.fixture
def push(monkeypatch, tmp_path):
    files = make_files_adapter(monkeypatch, tmp_path)
    adapter = StudioDeployAdapter(files._engine, files._node, files_adapter=files)

    async def push(**body):
        message = AppMessage(
            namespace=StudioDeployAdapter.NAMESPACE,
            type="push_creature_bundle",
            body=body,
            sender_node="ctrl",
            request_id=None,
            in_reply_to=None,
        )
        return await adapter._dispatch(message)

    return push


@pytest.mark.parametrize(
    "body",
    [
        {"files": {}},
        {"name": ".hidden", "files": {}},
        {"name": "my$name", "files": {}},
        {"name": "valid-name", "files": "no table"},
    ],
)
async def test_what_names_no_folder_of_files_is_refused(push, body):
    assert (await push(**body))["error"]["kind"] == "invalid"


async def test_a_folder_that_arrived_in_part_is_told_as_such(push, monkeypatch):
    """Else who sent it starts a creature from half of its files."""
    really = files_mod.replace_enrolled

    def full(source, target):
        if target.name == "b.txt":
            raise OSError("disk full")
        really(source, target)

    monkeypatch.setattr(files_mod, "replace_enrolled", full)
    files = {name: [sha(b"x"), b64(b"x")] for name in ("a.txt", "b.txt")}
    out = await push(name="half", files=files)
    assert (out["deployed"], out["remaining"]) == (["a.txt"], ["b.txt"])
    assert out["partial"] is True and "disk full" in out["error"]
