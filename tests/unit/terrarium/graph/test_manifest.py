import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import (
    GraphManifestError,
    GraphManifestVersionError,
    SessionNotResumableError,
)
from kohakuterrarium.bootstrap.llm import _extract_controller_data
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.llm.presets.catalog import ALIASES
from kohakuterrarium.llm.profiles.resolve import (
    profile_to_identifier,
    resolve_controller_llm,
)
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    GraphManifest,
    capture_manifest,
    checkpoint_graph,
    load_manifest,
    manifest_to_dict,
    saved_generations,
    parse_manifest,
    save_manifest,
)
from kohakuterrarium.terrarium.graph.topology import (
    ChannelInfo,
    GraphTopology,
    TopologyState,
)
from kohakuterrarium.terrarium.tools.spawn import GroupAddNodeTool


def _creature_row(
    creature_id="creature_a",
    name="alice",
    *,
    member_group=None,
    parent_creature_id=None,
    pwd="/work",
):
    return {
        "creature_id": creature_id,
        "name": name,
        "config_snapshot": pack_agent_config(AgentConfig(name=name)),
        "source_ref": f"@pkg/{name}",
        "config_name": f"{name}-config",
        "config_ref": f"@pkg/{name}",
        "pwd": pwd,
        "is_privileged": False,
        "parent_creature_id": parent_creature_id,
        "member_group": member_group,
    }


def _raw_manifest(**overrides):
    raw = {
        "kind": "kohakuterrarium.live_graph",
        "version": 1,
        "revision": 2,
        "graph_id": "graph_test",
        "creatures": [_creature_row()],
        "channels": [{"name": "tasks", "description": "Work"}],
        "listen": [["creature_a", "tasks"]],
        "send": [["creature_a", "tasks"]],
    }
    raw.update(overrides)
    return raw


class _Store:
    def __init__(self):
        self.meta = {}
        self._path = "test.kohakutr"

    def load_meta(self):
        return dict(self.meta)


class _Engine:
    def __init__(self, graph, creatures):
        self._topology = TopologyState(
            graphs={graph.graph_id: graph},
            creature_to_graph={cid: graph.graph_id for cid in graph.creature_ids},
        )
        self._creatures = creatures
        self._session_stores = {}

    def get_graph(self, graph_id):
        return self._topology.graphs[graph_id]

    def get_creature(self, creature_id):
        return self._creatures[creature_id]


def _runtime_creature(
    creature_id, name, *, pwd, source_ref, privileged=False, parent=None
):
    config = AgentConfig(name=f"{name}-config")
    agent = SimpleNamespace(config=config)
    return Creature(
        creature_id=creature_id,
        name=name,
        agent=agent,
        graph_id="graph_test",
        config=config,
        config_snapshot=pack_agent_config(config),
        source_ref=source_ref,
        config_name=config.name,
        config_ref=source_ref,
        build_pwd=pwd,
        is_privileged=privileged,
        parent_creature_id=parent,
    )


class TestGraphManifest:
    @pytest.mark.parametrize("privileged", [False, True])
    @pytest.mark.parametrize("start", [False, True])
    async def test_capture_preserves_runtime_model_without_mutating_config(
        self, tmp_path, privileged, start
    ):
        selector = "codex/gpt-6-astra@context=400k,reasoning=low,speed=normal"
        config = AgentConfig(
            name="worker", llm_profile="codex/gpt-6-astra", reasoning_effort="high"
        )
        async with Terrarium() as engine:
            creature = await engine.add_creature(
                config,
                llm=selector,
                pwd=str(tmp_path),
                io="headless",
                start=start,
                is_privileged=privileged,
            )
            captured = capture_manifest(engine, creature.graph_id)
            saved = captured.creatures[0].unpack_config()
            assert saved.llm_profile == selector
            assert saved.reasoning_effort == "high"
            assert creature.agent.config.llm_profile == "codex/gpt-6-astra"
            assert config.llm_profile == "codex/gpt-6-astra"

    @pytest.mark.parametrize(
        ("config_values", "build_selector", "switched_selector"),
        [
            pytest.param(
                {
                    "llm_profile": "anthropic/claude-opus-4.8",
                    "provider": "anthropic",
                },
                None,
                "codex/gpt-6-astra@context=400k,reasoning=low,speed=normal",
                id="provider",
            ),
            pytest.param(
                {
                    "llm_profile": "codex/gpt-6-astra",
                    "variation_selections": {"reasoning": "high"},
                },
                "codex/gpt-6-astra@context=400k,reasoning=high,speed=normal",
                "codex/gpt-6-astra@context=400k,reasoning=low,speed=normal",
                id="variations",
            ),
            pytest.param(
                {"llm_profile": "anthropic/claude-opus-4.8"},
                None,
                "gpt56",
                id="alias",
            ),
        ],
    )
    async def test_capture_keeps_build_selection_after_switch_model(
        self, tmp_path, config_values, build_selector, switched_selector
    ):
        config = AgentConfig(name="worker", **config_values)
        async with Terrarium(session_dir=tmp_path / "sessions") as engine:
            creature = await engine.add_creature(
                config,
                llm=build_selector,
                pwd=str(tmp_path),
                io="headless",
                start=False,
            )
            original = capture_manifest(engine, creature.graph_id)
            original_config = original.creatures[0].unpack_config()
            expected_profile = resolve_controller_llm(
                _extract_controller_data(original_config)
            )
            switched_profile = resolve_controller_llm({}, llm=switched_selector)
            assert switched_profile is not None
            identifier = creature.agent.switch_model(switched_selector)
            assert identifier == profile_to_identifier(switched_profile)
            if switched_selector in ALIASES:
                assert identifier.split("@", 1)[0] == "/".join(
                    ALIASES[switched_selector]
                )

            captured = capture_manifest(engine, creature.graph_id)
            saved = captured.creatures[0].unpack_config()
            assert saved.llm_profile == original_config.llm_profile
            assert saved.provider == original_config.provider
            assert saved.variation_selections == original_config.variation_selections
            assert saved.reasoning_effort == original_config.reasoning_effort
            restored_profile = resolve_controller_llm(_extract_controller_data(saved))
            assert restored_profile is not None
            assert restored_profile == expected_profile
            store = creature.agent.session_store
            assert store.state["worker:model_selection"] == identifier
            persisted_profile = resolve_controller_llm(
                {}, llm=store.state["worker:model_selection"]
            )
            assert persisted_profile == switched_profile

    @pytest.mark.parametrize(
        "selector",
        [None, "", " \t\n", "  codex/gpt-6-astra@reasoning=low \t"],
    )
    async def test_capture_strips_build_selector_and_ignores_blank(
        self, tmp_path, selector
    ):
        config = AgentConfig(name="worker", llm_profile="anthropic/claude-opus-4.8")
        async with Terrarium() as engine:
            creature = await engine.add_creature(
                config,
                llm=selector,
                pwd=str(tmp_path),
                io="headless",
                start=False,
            )
            captured = capture_manifest(engine, creature.graph_id)
            saved = captured.creatures[0].unpack_config()
            assert saved.llm_profile == ((selector or "").strip() or config.llm_profile)
            assert config.llm_profile == "anthropic/claude-opus-4.8"

    @pytest.mark.parametrize("sentinel", ["inherit", "default"])
    async def test_capture_child_sentinel_as_inherited_selector(
        self, tmp_path, sentinel
    ):
        selector = "codex/gpt-6-astra@context=400k,reasoning=low,speed=normal"
        child_path = tmp_path / "child.yaml"
        child_path.write_text(
            f"name: child\nllm: {sentinel}\n"
            "input: {type: none}\noutput: {type: none}\n",
            encoding="utf-8",
        )
        async with Terrarium() as engine:
            parent = await engine.add_creature(
                AgentConfig(name="parent"),
                llm=selector,
                pwd=str(tmp_path),
                io="headless",
                is_privileged=True,
            )
            result = await GroupAddNodeTool()._execute(
                {"config_path": str(child_path)},
                context=ToolContext(
                    agent_name=parent.name,
                    session=parent.agent.session,
                    working_dir=str(tmp_path),
                    environment=engine.environment(parent.graph_id),
                    creature_id=parent.creature_id,
                ),
            )
            assert result.error is None, result.error
            child_id = json.loads(result.output)["creature_id"]
            child = engine.get_creature(child_id)
            assert child.agent.config.llm_profile == sentinel
            captured = capture_manifest(engine, parent.graph_id)
            saved = next(
                item.unpack_config()
                for item in captured.creatures
                if item.creature_id == child_id
            )
            assert saved.llm_profile == selector
            profile = resolve_controller_llm(_extract_controller_data(saved))
            assert profile is not None
            assert profile_to_identifier(profile) == selector

    def test_round_trip_keeps_owners_places_and_the_cap(self):
        raw = _raw_manifest(
            creatures=[
                _creature_row() | {"generation": 1},
                _creature_row("creature_b", "bob", parent_creature_id="creature_a")
                | {"generation": 3},
            ],
            channels=[
                {"name": "tasks", "description": "", "creator": "creature_b"},
                {"name": "inbox", "description": "", "direct": True, "closed": False},
                {"name": "secret", "description": "", "closed": True},
            ],
            max_creatures=7,
        )
        out = manifest_to_dict(parse_manifest(raw))
        assert out["max_creatures"] == 7
        assert [c["generation"] for c in out["creatures"]] == [1, 3]
        by_name = {
            c["name"]: {key: c[key] for key in c if key != "name"}
            for c in out["channels"]
        }
        assert by_name == {
            "tasks": {"description": "", "creator": "creature_b"},
            "inbox": {"description": "", "direct": True, "closed": False},
            "secret": {"description": "", "closed": True},
        }
        again = parse_manifest(out)
        assert {c.name: (c.creator, c.closed) for c in again.channels} == {
            "tasks": ("creature_b", False),
            "inbox": (None, False),
            "secret": (None, True),
        }

    def test_places_are_counted_from_the_creators_where_none_is_recorded(self):
        def row(cid, parent=None, **more):
            made = _creature_row(cid, cid, parent_creature_id=parent)
            return made | {"is_privileged": False} | more

        manifest = parse_manifest(
            _raw_manifest(
                creatures=[
                    # As main saved it for a while, with the child before its creator.
                    row("leaf", "mid", generations=0),
                    row("mid", "top", generations="unlimited"),
                    row("top", is_privileged=True),
                    row("member"),
                    row("kept", "top", generation=4),
                    row("under", "kept"),
                ],
                channels=[],
                listen=[],
                send=[],
            )
        )
        assert saved_generations(manifest.creatures) == {
            "leaf": 2,
            "mid": 1,
            "top": 0,
            "member": 1,
            "kept": 4,
            "under": 5,
        }

    def test_a_session_without_the_new_records_loads(self):
        manifest = parse_manifest(
            _raw_manifest(
                channels=[
                    {"name": "tasks", "description": "Work"},
                    {"name": "alice", "description": "", "direct": True},
                ]
            )
        )
        assert manifest.max_creatures == 0
        assert manifest.creatures[0].generation is None
        assert {c.name: (c.creator, c.closed) for c in manifest.channels} == {
            "tasks": (None, False),
            "alice": (None, True),
        }

    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            ({"max_creatures": -1}, "max_creatures"),
            ({"creatures": [_creature_row() | {"generation": -1}]}, "generation"),
            ({"creatures": [_creature_row() | {"generation": "lots"}]}, "generation"),
            (
                {"channels": [{"name": "tasks", "description": "", "creator": "x"}]},
                "channels.creator",
            ),
            (
                {"channels": [{"name": "tasks", "description": "", "closed": "yes"}]},
                "closed",
            ),
        ],
    )
    def test_bad_ownership_records_are_refused(self, overrides, message):
        with pytest.raises(GraphManifestError, match=message):
            parse_manifest(_raw_manifest(**overrides))

    def test_round_trip_keeps_creature_order_and_sorts_the_rest(self):
        raw = _raw_manifest(
            creatures=[
                _creature_row("creature_b", "bob"),
                _creature_row("creature_a", "alice"),
            ],
            channels=[
                {"name": "zeta", "description": ""},
                {"name": "alpha", "description": "A"},
            ],
            listen=[["creature_b", "zeta"], ["creature_a", "alpha"]],
            send=[["creature_b", "alpha"], ["creature_a", "zeta"]],
        )

        payload = manifest_to_dict(parse_manifest(raw))

        assert [row["creature_id"] for row in payload["creatures"]] == [
            "creature_b",
            "creature_a",
        ]
        assert [row["name"] for row in payload["channels"]] == ["alpha", "zeta"]
        assert payload["listen"] == [
            ["creature_a", "alpha"],
            ["creature_b", "zeta"],
        ]
        assert manifest_to_dict(parse_manifest(payload)) == payload
        assert payload["creatures"][1]["config_name"] == "alice-config"
        assert payload["creatures"][1]["config_ref"] == "@pkg/alice"

    def test_direct_flag_round_trips_and_is_only_written_when_set(self):
        raw = _raw_manifest(
            channels=[
                {"name": "alice", "description": "Inbox", "direct": True},
                {"name": "tasks", "description": "Work"},
            ],
        )

        payload = manifest_to_dict(parse_manifest(raw))

        assert payload["channels"] == [
            {"name": "alice", "description": "Inbox", "direct": True},
            {"name": "tasks", "description": "Work"},
        ]
        assert manifest_to_dict(parse_manifest(payload)) == payload

    def test_legacy_recipe_direct_channel_is_backfilled_but_designed_one_is_not(
        self,
    ):
        raw = _raw_manifest(
            creatures=[
                _creature_row("creature_a", "alice"),
                _creature_row("creature_b", "deploy"),
            ],
            channels=[
                {"name": "alice", "description": "Direct channel to alice"},
                {"name": "deploy", "description": "Deployment planning"},
                {"name": "ghost", "description": "Direct channel to ghost"},
            ],
            listen=[],
            send=[],
        )

        channels = {c.name: c.direct for c in parse_manifest(raw).channels}

        assert channels == {"alice": True, "deploy": False, "ghost": False}

    def test_explicit_false_overrides_the_legacy_backfill(self):
        raw = _raw_manifest(
            channels=[
                {
                    "name": "alice",
                    "description": "Direct channel to alice",
                    "direct": False,
                }
            ],
            listen=[],
            send=[],
        )

        assert parse_manifest(raw).channels[0].direct is False

    def test_rejects_non_boolean_direct(self):
        raw = _raw_manifest(channels=[{"name": "tasks", "direct": "yes"}])

        with pytest.raises(GraphManifestError, match=r"channels\[0\]\.direct"):
            parse_manifest(raw)

    @pytest.mark.parametrize(
        ("change", "field"),
        [
            ({"kind": "other"}, "kind"),
            ({"version": 2}, "version"),
            ({"revision": -1}, "revision"),
            ({"graph_id": ""}, "graph_id"),
            ({"creatures": []}, "creatures"),
        ],
    )
    def test_rejects_invalid_top_level_fields(self, change, field):
        error_type = (
            GraphManifestVersionError if field == "version" else GraphManifestError
        )
        with pytest.raises(error_type) as raised:
            parse_manifest(_raw_manifest(**change))
        assert raised.value.field == field

    @pytest.mark.parametrize("duplicate_field", ["creature_id", "name"])
    def test_rejects_duplicate_creature_identity(self, duplicate_field):
        first = _creature_row()
        second = _creature_row("creature_b", "bob")
        second[duplicate_field] = first[duplicate_field]
        with pytest.raises(GraphManifestError, match="duplicate value"):
            parse_manifest(_raw_manifest(creatures=[first, second]))

    @pytest.mark.parametrize(
        "change",
        [
            {"channels": [{"name": "tasks"}, {"name": "tasks"}]},
            {"listen": [["missing", "tasks"]]},
            {"send": [["creature_a", "missing"]]},
            {"listen": [["creature_a", "tasks"], ["creature_a", "tasks"]]},
            {"creatures": [_creature_row(parent_creature_id="creature_missing")]},
        ],
    )
    def test_rejects_dangling_and_duplicate_relationships(self, change):
        with pytest.raises(GraphManifestError):
            parse_manifest(_raw_manifest(**change))

    def test_rejects_self_parent_and_parent_cycle(self):
        with pytest.raises(GraphManifestError, match="own parent"):
            parse_manifest(
                _raw_manifest(
                    creatures=[_creature_row(parent_creature_id="creature_a")]
                )
            )

        with pytest.raises(GraphManifestError, match="parent cycle"):
            parse_manifest(
                _raw_manifest(
                    creatures=[
                        _creature_row(
                            "creature_a", "alice", parent_creature_id="creature_b"
                        ),
                        _creature_row(
                            "creature_b", "bob", parent_creature_id="creature_a"
                        ),
                    ],
                    listen=[],
                    send=[],
                )
            )

    def test_rejects_invalid_config_snapshot(self):
        row = _creature_row()
        row["config_snapshot"] = {"unknown": "field"}
        with pytest.raises(GraphManifestError) as raised:
            parse_manifest(_raw_manifest(creatures=[row]))
        assert raised.value.field == "creatures[0].config_snapshot"

    @pytest.mark.parametrize(
        "change, field",
        [
            ({"kind": "other"}, "kind"),
            ({"version": 2}, "version"),
            ({"revision": -1}, "revision"),
            ({"graph_id": ""}, "graph_id"),
            ({"creatures": []}, "creatures"),
            ({"creatures": [_creature_row(), _creature_row(name="bob")]}, None),
            ({"creatures": [_creature_row(), _creature_row("creature_b")]}, None),
            ({"creatures": [_creature_row(parent_creature_id="missing")]}, None),
            ({"creatures": [_creature_row(parent_creature_id="creature_a")]}, None),
            (
                {
                    "creatures": [
                        _creature_row(parent_creature_id="creature_b"),
                        _creature_row(
                            "creature_b", "bob", parent_creature_id="creature_a"
                        ),
                    ]
                },
                None,
            ),
            (
                {
                    "creatures": [
                        {**_creature_row(), "config_snapshot": {"no": "field"}}
                    ]
                },
                "creatures[0].config_snapshot",
            ),
            ({"channels": [{"name": "tasks", "direct": "yes"}]}, "channels[0].direct"),
            ({"channels": [{"name": "tasks"}, {"name": "tasks"}]}, None),
            ({"listen": [["missing", "tasks"]]}, None),
            ({"send": [["creature_a", "missing"]]}, None),
            ({"listen": [["creature_a", "tasks"], ["creature_a", "tasks"]]}, None),
        ],
    )
    def test_a_damaged_manifest_is_refused(self, change, field):
        wanted = GraphManifestVersionError if field == "version" else GraphManifestError
        with pytest.raises(wanted) as raised:
            parse_manifest(_raw_manifest(**change))
        if field:
            assert raised.value.field == field

    def test_former_ids_are_optional_and_round_trip(self):
        plain = manifest_to_dict(parse_manifest(_raw_manifest()))
        assert "former_ids" not in plain["creatures"][0]
        row = {**_creature_row(), "former_ids": ["a", "b"]}
        parsed = parse_manifest(_raw_manifest(creatures=[row], listen=[], send=[]))
        assert parsed.creatures[0].former_ids == ("a", "b")
        assert manifest_to_dict(parsed)["creatures"][0]["former_ids"] == ["a", "b"]
        for wrong in ("a", [3], [""]):
            with pytest.raises(GraphManifestError) as raised:
                parse_manifest(_raw_manifest(creatures=[{**row, "former_ids": wrong}]))
            assert raised.value.field == "creatures[0].former_ids"

    def test_display_name_is_optional_and_round_trips(self):
        plain = manifest_to_dict(parse_manifest(_raw_manifest()))
        assert "display_name" not in plain["creatures"][0]
        row = {**_creature_row(), "display_name": "shown"}
        parsed = parse_manifest(_raw_manifest(creatures=[row]))
        assert parsed.creatures[0].display_name == "shown"
        assert manifest_to_dict(parsed)["creatures"][0]["display_name"] == "shown"
        row["display_name"] = 3
        with pytest.raises(GraphManifestError) as raised:
            parse_manifest(_raw_manifest(creatures=[row]))
        assert raised.value.field == "creatures[0].display_name"

    def test_created_name_is_optional_and_round_trips(self):
        plain = manifest_to_dict(parse_manifest(_raw_manifest()))
        assert "created_name" not in plain["creatures"][0]
        row = {**_creature_row(), "created_name": "first"}
        parsed = parse_manifest(_raw_manifest(creatures=[row]))
        assert parsed.creatures[0].created_name == "first"
        assert manifest_to_dict(parsed)["creatures"][0]["created_name"] == "first"

    def test_capture_records_provenance_topology_and_empty_channel(self):
        root = _runtime_creature(
            "creature_root",
            "root",
            pwd="/workspace/root",
            source_ref="@pkg/root",
            privileged=True,
        )
        child = _runtime_creature(
            "creature_child",
            "child",
            pwd="/workspace/child",
            source_ref="/configs/child",
            parent="creature_root",
        )
        graph = GraphTopology(
            graph_id="graph_test",
            creature_ids={"creature_root", "creature_child"},
            channels={
                "child": ChannelInfo("child", "Inbox", direct=True, closed=True),
                "empty": ChannelInfo("empty", "No edges"),
                "tasks": ChannelInfo("tasks", "Work"),
            },
            listen_edges={
                "creature_root": {"tasks"},
                "creature_child": set(),
            },
            send_edges={
                "creature_root": set(),
                "creature_child": {"tasks"},
            },
        )
        engine = _Engine(
            graph,
            {"creature_root": root, "creature_child": child},
        )

        payload = manifest_to_dict(capture_manifest(engine, "graph_test", revision=4))

        assert payload["revision"] == 4
        assert payload["channels"] == [
            {"name": "child", "description": "Inbox", "direct": True},
            {"name": "empty", "description": "No edges"},
            {"name": "tasks", "description": "Work"},
        ]
        assert payload["listen"] == [["creature_root", "tasks"]]
        assert payload["send"] == [["creature_child", "tasks"]]
        rows = {row["display_name"]: row for row in payload["creatures"]}
        assert rows["root"]["name"] == root.agent.config.name == "root-config"
        assert rows["root"]["is_privileged"] is True
        assert rows["root"]["pwd"] == "/workspace/root"
        assert rows["root"]["source_ref"] == "@pkg/root"
        assert rows["root"]["config_name"] == "root-config"
        assert rows["root"]["config_ref"] == "@pkg/root"
        assert rows["child"]["parent_creature_id"] == "creature_root"

    def test_capture_syncs_current_agent_config(self):
        creature = _runtime_creature(
            "creature_a",
            "alice",
            pwd="/work",
            source_ref=None,
        )
        creature.agent.config.output_wiring = []
        stale = pack_agent_config(AgentConfig(name="stale"))
        creature.config_snapshot = stale
        graph = GraphTopology(
            graph_id="graph_test",
            creature_ids={"creature_a"},
            listen_edges={"creature_a": set()},
            send_edges={"creature_a": set()},
        )
        engine = _Engine(graph, {"creature_a": creature})

        captured = capture_manifest(engine, "graph_test")

        assert captured.creatures[0].unpack_config().name == "alice-config"
        assert creature.config_snapshot["name"] == "alice-config"

    @pytest.mark.parametrize("missing", ["config_snapshot", "build_pwd"])
    def test_capture_rejects_unsupported_provenance(self, missing):
        creature = _runtime_creature(
            "creature_a",
            "alice",
            pwd="/work",
            source_ref=None,
        )
        setattr(creature, missing, None if missing == "config_snapshot" else "")
        graph = GraphTopology(
            graph_id="graph_test",
            creature_ids={"creature_a"},
            listen_edges={"creature_a": set()},
            send_edges={"creature_a": set()},
        )
        engine = _Engine(graph, {"creature_a": creature})

        with pytest.raises(SessionNotResumableError, match="alice"):
            capture_manifest(engine, "graph_test")

    def test_objects_a_creature_was_given_are_named(self):
        graph = GraphTopology(
            graph_id="graph_test",
            creature_ids={"creature_a"},
            channels={},
            listen_edges={"creature_a": set()},
            send_edges={"creature_a": set()},
        )
        creature = _runtime_creature(
            "creature_a", "alice", pwd="/work", source_ref="@pack/alice"
        )
        creature.injected_runtime = ("tools",)
        store = _Store()

        save_manifest(
            store,
            capture_manifest(_Engine(graph, {"creature_a": creature}), "graph_test"),
        )
        (saved,) = load_manifest(store).creatures
        assert saved.injected_runtime == ("tools",)

    def test_load_save_and_checkpoint_revision(self):
        store = _Store()
        save_manifest(store, parse_manifest(_raw_manifest()))
        assert load_manifest(store).revision == 2

        creature = _runtime_creature(
            "creature_a",
            "alice",
            pwd="/work",
            source_ref="@pkg/alice",
        )
        graph = GraphTopology(
            graph_id="graph_test",
            creature_ids={"creature_a"},
            listen_edges={"creature_a": set()},
            send_edges={"creature_a": set()},
        )
        engine = _Engine(graph, {"creature_a": creature})
        engine._session_stores["graph_test"] = store

        manifest = checkpoint_graph(engine, "graph_test")

        assert isinstance(manifest, GraphManifest)
        assert manifest.revision == 3
        assert store.meta[MANIFEST_KEY]["revision"] == 3

    def test_absent_load_and_unpersisted_checkpoint_are_noops(self):
        store = _Store()
        assert load_manifest(store) is None

        # The checkpoint tombstone (key present, value None) reads as
        # absent — resume must fall back to the legacy paths, not parse it.
        store.meta[MANIFEST_KEY] = None
        assert load_manifest(store) is None

        graph = GraphTopology(graph_id="graph_test")
        engine = _Engine(graph, {})
        assert checkpoint_graph(engine, "graph_test") is None

    def test_member_group_round_trips_and_is_only_written_when_set(self):
        payload = manifest_to_dict(
            parse_manifest(
                _raw_manifest(
                    creatures=[
                        _creature_row(member_group="k"),
                        _creature_row("creature_b", "bob"),
                    ]
                )
            )
        )
        rows = {row["creature_id"]: row for row in payload["creatures"]}
        assert rows["creature_a"]["member_group"] == "k"
        assert "member_group" not in rows["creature_b"]
        assert manifest_to_dict(parse_manifest(payload)) == payload

    def test_legacy_row_has_no_member_group_and_non_string_is_rejected(self):
        legacy = parse_manifest(_raw_manifest())
        assert legacy.creatures[0].member_group is None
        with pytest.raises(GraphManifestError):
            parse_manifest(
                _raw_manifest(
                    creatures=[_creature_row(member_group=7)],
                )
            )

    def test_capture_records_member_groups(self):
        creature = _runtime_creature(
            "creature_a",
            "alice",
            pwd="/work",
            source_ref="@pkg/alice",
        )
        graph = GraphTopology(
            graph_id="graph_test",
            creature_ids={"creature_a"},
            listen_edges={"creature_a": set()},
            send_edges={"creature_a": set()},
            member_groups={"creature_a": "members_k"},
        )
        engine = _Engine(graph, {"creature_a": creature})

        manifest = capture_manifest(engine, "graph_test")

        assert manifest.creatures[0].member_group == "members_k"
