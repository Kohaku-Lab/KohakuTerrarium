import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.sessions import remote_terrarium
from kohakuterrarium.terrarium.service.service import CreatureInfo
from kohakuterrarium.terrarium.graph.topology import GraphTopology


async def _no_creatures():
    return ()


class TestStartRemoteTerrarium:
    async def test_duplicate_dangerous_names_keep_persistence_worker_owned(
        self, tmp_path, monkeypatch
    ):
        recipe_dir = tmp_path / "remote-recipe"
        recipe_dir.mkdir()
        recipe_path = recipe_dir / "terrarium.yaml"
        recipe_path.write_text("terrarium:\n  name: safe-recipe\n", encoding="utf-8")

        async def deploy(*args, **kwargs):
            return "C:/worker/recipes/deployed"

        class RemoteRecipeService:
            def __init__(self):
                self.calls = []

            async def apply_recipe(self, recipe, **kwargs):
                self.calls.append({"recipe": recipe, **kwargs})
                index = len(self.calls)
                creature_id = f"worker-{index}"
                graph_id = f"graph-{index}"
                return (
                    GraphTopology(graph_id=graph_id, creature_ids={creature_id}),
                    [
                        CreatureInfo(
                            creature_id=creature_id,
                            name="worker",
                            graph_id=graph_id,
                            is_running=True,
                            is_privileged=True,
                            parent_creature_id=None,
                            listen_channels=(),
                            send_channels=(),
                        )
                    ],
                )

            async def remove_creature(self, creature_id):
                raise AssertionError(f"unexpected compensation for {creature_id}")

        remote = RemoteRecipeService()
        service = SimpleNamespace(
            host=object(),
            _home={},
            connected_nodes=lambda: ("worker-1",),
            service_for=lambda node: remote,
        )
        monkeypatch.setattr(remote_terrarium, "deploy_creature_to_node", deploy)
        monkeypatch.setattr(
            remote_terrarium,
            "load_terrarium_config",
            lambda path: SimpleNamespace(name="safe-recipe", creatures=[], root=None),
        )

        dangerous_name = "../../shared-session"
        first = await remote_terrarium.start_remote_terrarium(
            service,
            config_path=str(recipe_path),
            name=dangerous_name,
            pwd=None,
            llm=None,
            on_node="worker-1",
        )
        second = await remote_terrarium.start_remote_terrarium(
            service,
            config_path=str(recipe_path),
            name=dangerous_name,
            pwd=None,
            llm=None,
            on_node="worker-1",
        )

        assert first.name == dangerous_name
        assert second.name == f"{dangerous_name} #2"
        assert first.session_id != second.session_id
        assert [call["persist"] for call in remote.calls] == [True, True]
        assert all("session_path" not in call for call in remote.calls)

    async def test_post_apply_failure_discards_complete_worker_recipe(
        self, tmp_path, monkeypatch
    ):
        recipe_dir = tmp_path / "remote-recipe"
        recipe_dir.mkdir()
        recipe_path = recipe_dir / "terrarium.yaml"
        recipe_path.write_text("terrarium:\n  name: safe-recipe\n", encoding="utf-8")

        async def deploy(*args, **kwargs):
            return "C:/worker/recipes/deployed"

        creature = CreatureInfo(
            creature_id="worker-1",
            name="worker",
            graph_id="graph-1",
            is_running=True,
            is_privileged=True,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )

        class RemoteRecipeService:
            def __init__(self):
                self.discarded = []
                self.removed = []

            async def apply_recipe(self, recipe, **kwargs):
                return (
                    GraphTopology(graph_id="graph-1", creature_ids={"worker-1"}),
                    [creature],
                )

            async def discard_recipe(self, graph_id):
                self.discarded.append(graph_id)

            async def remove_creature(self, creature_id):
                self.removed.append(creature_id)

        remote = RemoteRecipeService()
        service = SimpleNamespace(
            host=object(),
            _home={"worker-1": "other-node"},
            _creature_name_cache={"worker-1": {("graph-0", "other-node", "worker-1")}},
            list_creatures=_no_creatures,
            connected_nodes=lambda: ("worker-node",),
            service_for=lambda node: remote,
        )
        monkeypatch.setattr(remote_terrarium, "deploy_creature_to_node", deploy)

        with pytest.raises(ValueError, match="creature_id collision"):
            await remote_terrarium.start_remote_terrarium(
                service,
                config_path=str(recipe_path),
                name=None,
                pwd=None,
                llm=None,
                on_node="worker-node",
            )

        assert remote.discarded == ["graph-1"]
        assert remote.removed == []
        assert service._home == {"worker-1": "other-node"}

    async def test_a_running_start_holds_its_ids_and_not_the_others(
        self, tmp_path, monkeypatch
    ):
        """A start on a stuck worker; it is cancelled, or its worker fails."""
        recipe_path = tmp_path / "team.yaml"
        recipe_path.write_text(
            "terrarium:\n  name: team\n  creatures:\n    - {name: coder}\n",
            encoding="utf-8",
        )

        async def deploy(*args, **kwargs):
            return "/worker/team"

        class Worker:
            def __init__(self):
                self.taken = []
                self.asked = asyncio.Event()
                self.answer = asyncio.get_running_loop().create_future()

            async def apply_recipe(self, recipe, *, taken_ids, **kwargs):
                self.taken.append(taken_ids)
                self.asked.set()
                graph_id = await self.answer
                return GraphTopology(graph_id=graph_id), []

        monkeypatch.setattr(remote_terrarium, "deploy_creature_to_node", deploy)
        service = SimpleNamespace(
            host=object(),
            _home={},
            _id_claims=[],
            _creature_name_cache={},
            list_creatures=_no_creatures,
            connected_nodes=lambda: ("stuck", "ready"),
            service_for=lambda node: workers[node],
        )

        def start(node):
            return asyncio.create_task(
                remote_terrarium.start_remote_terrarium(
                    service,
                    config_path=str(recipe_path),
                    name=None,
                    pwd=None,
                    llm=None,
                    on_node=node,
                )
            )

        for end in ("cancelled", "failed"):
            workers = {"stuck": Worker(), "ready": Worker()}
            workers["ready"].answer.set_result(f"graph-{end}")
            stuck = start("stuck")
            await workers["stuck"].asked.wait()
            session = await asyncio.wait_for(start("ready"), timeout=5)
            assert session.session_id == f"graph-{end}"
            assert workers["ready"].taken == [{"coder"}]
            assert [claim.ids for claim in service._id_claims] == [{"coder"}]

            if end == "cancelled":
                stuck.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await stuck
            else:
                workers["stuck"].answer.set_exception(RuntimeError("no disk"))
                with pytest.raises(RuntimeError, match="no disk"):
                    await stuck
            assert service._id_claims == []
            await start("ready")
            assert workers["ready"].taken[-1] == set()

    async def test_remote_discard_finishes_under_cancellation(self):
        started = asyncio.Event()
        release = asyncio.Event()
        discarded = []

        class RemoteRecipeService:
            async def discard_recipe(self, graph_id):
                started.set()
                await release.wait()
                discarded.append(graph_id)

        task = asyncio.create_task(
            remote_terrarium._discard_remote_recipe(
                RemoteRecipeService(),
                "graph-1",
            )
        )
        await started.wait()
        task.cancel()
        release.set()

        with pytest.raises(asyncio.CancelledError):
            await task
        assert discarded == ["graph-1"]
