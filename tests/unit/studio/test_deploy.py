"""A creature goes to a worker whole, and nothing there is written over."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.studio import deploy as deploy_mod
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.loop_witness import LoopWitness


class _Machine:
    """Answers every request with the same body."""

    def __init__(self, answer):
        self._answer = answer

    async def request(self, **_asked):
        return self._answer


HALF = {"partial": True, "deployed": ["a"], "remaining": ["b"], "error": "disk full"}


@pytest.mark.parametrize(
    "answer, said",
    [
        ({"error": {"kind": "invalid", "message": "bad ref"}}, "bad ref"),
        ({**HALF, "target_path": "/there"}, "partial.*disk full"),
    ],
)
async def test_what_did_not_arrive_whole_is_not_started(tmp_path, answer, said):
    (tmp_path / "config.yaml").write_text("name: x")
    with pytest.raises(deploy_mod.DeployError, match=said):
        await deploy_mod.deploy_creature_to_node(_Machine(answer), "w1", tmp_path)


async def test_the_folder_is_read_off_the_loop(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text("name: x")
    witness = LoopWitness(asyncio.get_running_loop())
    walk = deploy_mod.carried_creature

    def observed_walk(root):
        witness.observe()
        return walk(root)

    monkeypatch.setattr(deploy_mod, "carried_creature", observed_walk)
    machine = _Machine({"target_path": "/there"})
    sent = await deploy_mod.deploy_creature_to_node(machine, "w1", tmp_path)
    assert witness.never_blocked and sent == "/there"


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
