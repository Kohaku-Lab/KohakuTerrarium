"""Unit tests for :mod:`kohakuterrarium.studio.deploy`."""

import asyncio
import base64
import hashlib
from pathlib import Path

import pytest

from kohakuterrarium.studio import deploy as deploy_mod
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.loop_witness import LoopWitness


class _FakeSender:
    def __init__(self, response=None, raises=None):
        self._response = response or {"target_path": "/remote/path", "deployed": []}
        self._raises = raises
        self.calls = []

    async def request(self, *, to_node, namespace, type, body, timeout):
        self.calls.append(
            {
                "to": to_node,
                "namespace": namespace,
                "type": type,
                "body": body,
                "timeout": timeout,
            }
        )
        if self._raises:
            raise self._raises
        return self._response


# ── deploy_creature_to_node ──────────────────────────────────


class TestDeployCreatureToNode:

    async def test_remote_error_raises(self, tmp_path):
        (tmp_path / "config.yaml").write_text("name: x")
        sender = _FakeSender(
            response={"error": {"kind": "invalid", "message": "bad ref"}}
        )
        with pytest.raises(deploy_mod.DeployError, match="invalid"):
            await deploy_mod.deploy_creature_to_node(sender, "worker-1", tmp_path)

    async def test_partial_response_raises(self, tmp_path):
        (tmp_path / "config.yaml").write_text("name: x")
        sender = _FakeSender(
            response={
                "partial": True,
                "deployed": ["a"],
                "remaining": ["b"],
                "error": "failed to commit 'b': disk full",
            }
        )
        with pytest.raises(deploy_mod.DeployError, match="partial.*disk full"):
            await deploy_mod.deploy_creature_to_node(sender, "worker-1", tmp_path)

    async def test_workspace_walk_runs_off_the_loop(self, tmp_path, monkeypatch):
        (tmp_path / "config.yaml").write_bytes(b"name: alice")
        witness = LoopWitness(asyncio.get_running_loop())
        walk = deploy_mod.carried_creature

        def observed_walk(root):
            witness.observe()
            return walk(root)

        monkeypatch.setattr(deploy_mod, "carried_creature", observed_walk)
        sender = _FakeSender(response={"target_path": "/remote/alice"})

        out = await deploy_mod.deploy_creature_to_node(sender, "worker-1", tmp_path)

        assert witness.never_blocked
        assert out == "/remote/alice"
        assert sender.calls[0]["body"] == {
            "name": tmp_path.name,
            "files": {
                "config.yaml": [
                    hashlib.sha256(b"name: alice").hexdigest(),
                    base64.b64encode(b"name: alice").decode("ascii"),
                ]
            },
        }


class TestSentAgain:
    """Against the folder of a real worker."""

    async def test_changed_files_get_a_folder_of_their_own(self, tmp_path, monkeypatch):
        """What a creature there may use stays as it is."""
        source = tmp_path / "src" / "ann"
        source.mkdir(parents=True)
        async with host_and_worker(tmp_path, monkeypatch) as one:
            seen = {}
            for text in ("name: a", "name: b", "name: a", "name: b"):
                (source / "config.yaml").write_text(text)
                sent = await deploy_mod.deploy_creature_to_node(
                    one.service.host, "w1", source
                )
                assert seen.setdefault(text, sent) == sent
            assert len(set(seen.values())) == 2
            for text, folder in seen.items():
                assert (Path(folder) / "config.yaml").read_text() == text

    async def test_a_creature_that_wrote_into_its_folder_starts_again(
        self, tmp_path, monkeypatch
    ):
        source = tmp_path / "src" / "ann"
        source.mkdir(parents=True)
        (source / "facts.md").write_text("none yet")
        async with host_and_worker(tmp_path, monkeypatch) as one:
            for learned in ("the first", "the second", "the third"):
                sent = await deploy_mod.deploy_creature_to_node(
                    one.service.host, "w1", source
                )
                (Path(sent) / "facts.md").write_text(learned)

    async def test_two_recipes_whose_files_are_called_the_same(
        self, tmp_path, monkeypatch
    ):
        async with host_and_worker(tmp_path, monkeypatch) as one:
            for team in ("reds", "blues"):
                folder = tmp_path / team
                member = folder / "creatures" / "ann"
                member.mkdir(parents=True)
                (member / "config.yaml").write_text("name: ann\n")
                recipe = folder / "terrarium.yaml"
                recipe.write_text(
                    f"terrarium:\n  name: {team}\n  creatures:\n"
                    f"    - {{ name: {team}-ann, base_config: ./creatures/ann }}\n"
                )
                started = await lifecycle.start_terrarium(
                    one.service, config_path=str(recipe), on_node="w1"
                )
                [ann] = started.creatures
                assert ann["name"] == f"{team}-ann"
