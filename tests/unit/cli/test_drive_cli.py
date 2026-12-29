"""``kt drive`` on a saved session, ``kt config drive``, and what a run takes from it."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.cli import drive, main
from kohakuterrarium.cli.run import run
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.identity.drive_settings import settings
from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM

ANY = {"status": None, "kind": None, "mine": False}


@pytest.fixture
def kt(monkeypatch, capsys):
    def ran(*words) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", ["kt", *map(str, words)])
        code = main()
        out, err = capsys.readouterr()
        return code, out or err

    return ran


@pytest.fixture
async def session(tmp_path):
    path = tmp_path / "s.kohakutr"
    async with Terrarium() as engine:
        await engine.add_creature(
            AgentConfig(name="worker"),
            creature_id="worker",
            session=path,
            pwd=tmp_path,
            llm=ScriptedLLM(["done"]),
            io="headless",
        )
    return path


def test_a_script_manages_the_drives_of_a_session(session, kt):
    def on(*words):
        return kt("drive", "--session", session, *words)

    def record(*words):
        code, said = kt("drive", "--session", session, "--json", *words)
        assert code == drive.EXIT_OK, said
        return json.loads(said)

    assert kt("drive", "--session", session)[0] == drive.EXIT_USAGE
    new = ("create", "--kind", "generic", "--title")
    made = record(*new, "watch", "--priority", "2")
    name, revision = made["drive_id"], made["revision"]
    assert (made["scope_type"], made["priority"]) == ("graph", 2)
    # A scope of one creature names it; it is never taken to be the graph.
    code, said = on(*new, "own", "--scope", "creature")
    assert code == drive.EXIT_USAGE and "--creature" in said
    own = record(*new, "own", "--scope", "creature", "--creature", "worker")
    assert (own["scope_type"], own["scope_id"]) == ("creature", "worker")

    code, table = on("list")
    assert code == drive.EXIT_OK and name in table and own["drive_id"] in table
    assert len(record("list")["drives"]) == 2
    assert record("show", name)["title"] == "watch"
    assert "deliveries" in record("deliveries", name)

    # Nothing is changed over the head of somebody else.
    pause = ("transition", name, "paused", "--revision")
    code, said = on(*pause[:-1])
    assert code == drive.EXIT_USAGE and "--revision" in said
    assert on(*pause, 999)[0] == drive.EXIT_CONFLICT
    code, said = on(*pause, revision)
    assert code == drive.EXIT_OK and "Paused by the user, " in said
    now = record("show", name)
    assert now["status"] == "paused"
    given = record("assign", name, "worker", "--revision", now["revision"])
    assert given["assignee_creature_id"] == "worker"

    for words in (("show", "ghost"), ("transition", "ghost", "paused", "--revision=1")):
        assert on(*words)[0] == drive.EXIT_NOT_FOUND
    assert on(*new, "x", "--graph", "ghost")[0] == drive.EXIT_ERROR
    assert kt("drive", "--session", "ghost", "list")[0] == drive.EXIT_NOT_FOUND


async def test_with_two_graphs_the_one_is_named_or_follows_from_the_creature(
    tmp_path, monkeypatch, capsys
):
    async with Terrarium() as engine:
        first, second = [
            await engine.add_creature(
                AgentConfig(name=name),
                creature_id=name,
                pwd=tmp_path,
                llm=ScriptedLLM([]),
                io="headless",
            )
            for name in ("first", "second")
        ]
        assert first.graph_id != second.graph_id

        async def nothing():
            return None

        async def resumed(_path):
            service = LocalTerrariumService(engine)
            return SimpleNamespace(service=service, shutdown=nothing)

        monkeypatch.setattr(Studio, "resume", resumed)
        monkeypatch.setattr(drive, "resolve_session", lambda _name: "s")

        async def kt(verb, **given):
            options = {"graph": None, "creature": None, "scope": "graph"}
            options |= {"kind": "generic"} | given
            base = {"session": "s", "json": True, "title": "t"}
            args = SimpleNamespace(**base, priority=0, spec_json=None, **options)
            code = await drive._run(args, verb)
            out, err = capsys.readouterr()
            if code == drive.EXIT_OK:
                return json.loads(out)
            assert out == "", "standard output is for the JSON"
            return code, err

        code, said = await kt("create")
        assert code == drive.EXIT_ERROR and "--graph" in said
        made = await kt("create", graph=second.graph_id)
        assert made["scope_id"] == second.graph_id
        await kt("create", scope="creature", creature="second")
        assert len((await kt("list", graph=second.graph_id, **ANY))["drives"]) == 2
        given = {"drive_id": made["drive_id"], "revision": made["revision"]}
        given = await kt("assign", creature="second", **given)
        assert given["assignee_creature_id"] == "second"


def test_what_the_settings_say_is_what_a_run_starts_with(kt, tmp_path, monkeypatch):
    engines = []
    enter = Terrarium.__aenter__

    async def entered(engine):
        engines.append(engine)
        return await enter(engine)

    monkeypatch.setattr(Terrarium, "__aenter__", entered)
    (tmp_path / "config.yaml").write_text("name: solo\n", encoding="utf-8")

    def drives():
        code = run.run_agent_cli(str(tmp_path), "ERROR", session=None, task=Task("hi"))
        assert code == 0
        return engines[-1].drives

    def change(*words):
        assert kt("config", "drive", "set", *words)[0] == 0

    code, said = kt("config", "drive", "show")
    assert code == 0 and "runtime.enabled: True" in said and "goal" in said
    assert drives() is not None
    assert kt("config", "drive", "set")[0] == 2
    change("max_active_per_creature", "4")
    change("registration:generic", "on")
    assert settings.load_settings().runtime.max_active_per_creature == 4
    assert "generic" in kt("config", "drive", "registrations")[1]
    said = kt("config", "drive", "apply")[1]
    assert "when it starts again" in said and "generic" in said
    change("enabled", "false")
    said = kt("config", "drive", "apply")[1]
    assert "Drives are off" in said and "generic" not in said
    assert drives() is None
