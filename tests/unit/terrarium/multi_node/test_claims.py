"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.claims`."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    save_manifest,
)
from kohakuterrarium.terrarium.multi_node.claims import (
    choose_for_recipe,
    choose_for_saved,
    claim_ids,
)

TEAM = choose_for_recipe(("coder", "tester"))


class _Service:
    """Two workers, whose creature list can be held back."""

    def __init__(self, **live):
        self._id_claims = []
        self._creature_name_cache = {}
        self.live = {node: set(ids) for node, ids in live.items()}
        self.answer = asyncio.Event()
        self.answer.set()

    async def list_creatures(self):
        seen = {
            creature_id: {("g", node, creature_id)}
            for node, ids in self.live.items()
            for creature_id in ids
        }
        await self.answer.wait()
        self._creature_name_cache = seen


class TestClaimIds:
    async def test_each_open_claim_gets_ids_of_its_own(self):
        service = _Service(w1={"coder"}, w2=())
        with claim_ids(service) as first, claim_ids(service) as second:
            taken = await asyncio.gather(
                first.take("w1", TEAM), second.take("w2", TEAM)
            )
            # w1 knows its own creatures; w2 is told of them and of the claim.
            assert taken == [set(), {"coder", "coder_2", "tester"}]
            assert first.ids == {"coder_2", "tester"}
            assert second.ids == {"coder_3", "tester_2"}
        assert service._id_claims == []

    async def test_one_claim_takes_ids_for_several_workers(self):
        service = _Service(w1=(), w2=())
        with claim_ids(service) as claim:
            assert await claim.take("w1", TEAM) == set()
            assert await claim.take("w2", TEAM) == {"coder", "tester"}
            assert claim.ids == {"coder", "tester", "coder_2", "tester_2"}

    @pytest.mark.parametrize("end", [RuntimeError, asyncio.CancelledError])
    async def test_ids_are_free_after_any_end(self, end):
        service = _Service(w1=(), w2=())
        with pytest.raises(end):
            with claim_ids(service) as claim:
                await claim.take("w1", TEAM)
                raise end
        assert service._id_claims == []
        with claim_ids(service) as claim:
            assert await claim.take("w2", TEAM) == set()
            assert claim.ids == {"coder", "tester"}

    async def test_a_start_that_ends_during_the_question_still_counts(self):
        """The list was read before the other start put its creatures there."""
        service = _Service(w1=(), w2=())
        with claim_ids(service) as late:
            with claim_ids(service) as early:
                await early.take("w1", TEAM)
                service.answer.clear()
                asking = asyncio.create_task(late.take("w2", TEAM))
                await asyncio.sleep(0)
                service.live["w1"] = {"coder", "tester"}
            service.answer.set()
            assert await asking == {"coder", "tester"}
            assert late.ids == {"coder_2", "tester_2"}

    async def test_a_service_without_workers_has_nothing_to_avoid(self):
        with claim_ids(SimpleNamespace()) as claim:
            assert await claim.take("w1", TEAM) == set()
            assert claim.ids == {"coder", "tester"}


class TestChooseForSaved:
    def _save(self, path, members):
        store = SessionStore(str(path))
        store.init_meta(
            session_id="s",
            config_type="terrarium",
            config_path="",
            pwd="/work",
            agents=["coder"],
        )
        if members:
            save_manifest(store, GraphManifest("s", members, (), (), ()))
        store.close()
        return path

    def test_saved_ids_and_former_ids_are_used(self, tmp_path):
        member = ManifestCreature(
            creature_id="coder_3",
            name="coder",
            config_snapshot={"name": "coder"},
            source_ref=None,
            pwd="/work",
            is_privileged=False,
            parent_creature_id=None,
            former_ids=("coder",),
        )
        choose = choose_for_saved(self._save(tmp_path / "a.kohakutr", (member,)))
        assert set(choose(set())) == {"coder_3"}
        assert set(choose({"coder_3"})) == {"coder"}
        assert set(choose({"coder_3", "coder"})) == {"coder_2"}

    def test_a_session_without_a_manifest_goes_by_its_names(self, tmp_path):
        choose = choose_for_saved(self._save(tmp_path / "b.kohakutr", ()))
        assert set(choose({"coder"})) == {"coder_2"}
