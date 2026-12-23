"""A creature goes on with its own pearl after its session was resumed."""

from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM


def _call(body="", **args):
    lines = "".join(f"@@{key}={value}\n" for key, value in args.items())
    return f"[/canvas]\n{lines}{body}[canvas/]"


async def test_the_first_edit_after_a_resume_is_applied(tmp_path):
    folder = tmp_path / "writer"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: writer\nsystem_prompt: Write.\ntool_format: bracket\n"
        "input: {type: none}\noutput: {type: none}\ntools: [{name: canvas}]\n",
        encoding="utf-8",
    )
    make = _call("# Plan\n\nMonday\n", action="make", kind="doc", title="Plan")
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        creature = await engine.add_creature(
            str(folder), llm=ScriptedLLM([make, "made"])
        )
        assert (await creature.run("a plan")).ok
        store = creature.agent.session_store
        path, (pearl,) = store.path, list_pearls(store, creature.name)

    edit = _call(
        action="edit",
        pearl=pearl["pearl_id"],
        edits='[{"find": "Monday", "replace": "Tuesday"}]',
    )
    llm = ScriptedLLM([edit, "changed"])
    async with await Terrarium.resume(path, llm=llm) as engine:
        (creature,) = engine.list_creatures()
        assert (await creature.run("on Tuesday")).ok
        assert "is now version 2" in str(llm.last_messages)
        (pearl,) = list_pearls(creature.agent.session_store, creature.name)
        assert [version["number"] for version in pearl["versions"]] == [1, 2]
