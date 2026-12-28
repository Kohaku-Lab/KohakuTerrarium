"""What people read a session by: its lists, last exchanges and search results."""

from pathlib import Path

import pytest

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.memory.model import CREATURE
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.history import history_index_payload
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.waiting import wait_until

MEMBER = """\
name: {name}
system_prompt: You work in a team.
input: {{type: none}}
output: {{type: none}}
"""
HELPER = MEMBER.replace("You work", "You are {{{{ agent_name }}}}. You work")
HELPER += "memory: {{folder: creature}}\n"


class ForHelpers(BasePlugin):
    """Meets creatures called helper, and counts in its state how often it met one."""

    name = "for_helpers"
    applies_to = {"agent_names": ["helper"]}

    def __init__(self):
        super().__init__()
        self.met = []

    async def on_load(self, context):
        self.context = context

    async def pre_llm_call(self, messages, **kwargs):
        count = (self.context.get_state("count") or 0) + 1
        self.context.set_state("count", count)
        self.met.append((self.context.creature.name, count))


async def test_a_team_is_listed_by_what_its_user_said(tmp_path, monkeypatch):
    """The user speaks to a member whose answers go to the lead by a wire; then the
    lists, the last exchanges and the search show nothing of how it got there."""
    folder = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))

    def member(name: str) -> str:
        home = tmp_path / name
        home.mkdir()
        (home / "config.yaml").write_text(MEMBER.format(name=name), encoding="utf-8")
        return str(home)

    async with Terrarium(session_dir=folder) as engine:
        lead = await engine.add_creature(
            member("lead"), creature_id="lead_1a2b3c4d", llm=ScriptedLLM(["Noted."] * 3)
        )
        scout = await engine.add_creature(
            member("scout"),
            graph=lead.graph_id,
            creature_id="scout_9b4f82e2",
            llm=ScriptedLLM(["Seven files."] * 3),
        )
        await engine.wire_output(scout, {"to": lead.creature_id, "with_content": True})
        path = Path(engine._session_stores[lead.graph_id].path)

        async def heard(times: int) -> None:
            def said() -> bool:
                messages = lead.agent.controller.conversation.get_messages()
                return sum(m.role == "assistant" for m in messages) == times

            await wait_until(said, what="the lead to answer the report")

        # A trigger woke the member: nobody typed a word, so the team is its name.
        await scout.agent.post_event(TriggerEvent(type="timer", content="Look again"))
        await heard(1)
        await wait_until(
            lambda: read_entry_from_disk(path).last_reply == "Noted.",
            what="the answer to be saved",
        )
        before = read_entry_from_disk(path)
        assert (before.shown, before.last_user) == ("", "")

        await scout.agent.run(
            [
                {"type": "text", "text": "Count the files"},
                {"type": "text", "text": "[direct from lead] And the folders"},
            ]
        )
        await heard(2)

    close_session_index()
    studio = Studio()

    def listed() -> dict:
        (row,) = studio.persistence.list(full_rescan=True)
        return row

    row = listed()
    assert (row["title"], row["preview"]) == ("", "Count the files")
    assert row["summary"] in ("", "Count the files")

    store = SessionStore(path)
    quoted = studio.persistence.viewer.exchanges(store, path.stem, limit=1)
    store.close()
    (last,) = quoted["exchanges"]
    assert (last["by"], last["user"]) == ("scout", "Seven files.")
    found = await studio.sessions.search_history(path.stem, "Seven", mode="fts")
    texts = {one["content"] for one in found["results"]}
    assert texts == {"Seven files."}

    # What KT called a session after a report is no name; what a person wrote stays.
    report = "[output-wire from scout_9b4f82e2] Seven files."
    for source, shown in (("heuristic", ""), ("llm", ""), ("user", report)):
        store = SessionStore(path)
        store.meta["summary"] = {"text": report, "source": source}
        store.close()
        assert listed()["summary"] == shown, source
    store = SessionStore(path)
    store.meta["name"] = report
    store.close()
    assert listed()["title"] == report
    close_session_index()


async def test_who_left_a_team_keeps_its_name_in_the_history(tmp_path, monkeypatch):
    """Three helpers of one name come and go, on no channel: each has the kept notes of
    the one before and the plugins for that name, and nothing of what was said to it. The
    team is joined with another; its history still calls them by their name. The last one
    stays, renamed, through a restart."""
    folder = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))

    def member(name: str) -> str:
        home = tmp_path / name
        home.mkdir(exist_ok=True)
        config = HELPER if name == "helper" else MEMBER
        (home / "config.yaml").write_text(config.format(name=name), encoding="utf-8")
        return str(home)

    async def kept(creature) -> list[tuple[str, str]]:
        notes = await creature.agent.memory_notes()
        return [(note.name, note.text) for note in notes if note.where == "kept"]

    helpers = ("helper_9b4f82e2", "helper_1c803bef", "helper_77d01c55")
    async with Terrarium(session_dir=folder) as engine:
        lead = await engine.add_creature(
            member("lead"), creature_id="lead_1a2b3c4d", llm=ScriptedLLM(["Noted."])
        )
        for number, own in enumerate(helpers):
            llm, plugin = ScriptedLLM(["Done."]), ForHelpers()
            helper = await engine.add_creature(
                member("helper"),
                graph=lead.graph_id,
                creature_id=own,
                llm=llm,
                plugins=[plugin],
            )
            assert await kept(helper) == [(f"job {n}", "done") for n in range(number)]
            await helper.agent.run(f"Help with {number}")
            sent = str(llm.call_log)
            assert "You are helper." in sent
            assert [n for n in range(3) if f"Help with {n}" in sent] == [number]
            assert plugin.met == [("helper", 1)]
            note = await helper.agent.kept_notes.write(
                f"job {number}", "done", CREATURE
            )
            assert note.by == "creature:helper"
            if own != helpers[-1]:
                await engine.remove_creature(helper)
        other = await engine.add_creature(
            member("other"), creature_id="other_5e6f7a8b", llm=ScriptedLLM(["Hello."])
        )
        await engine.connect(lead, other, channel="work")
        path = Path(engine._session_stores[lead.graph_id].path)

    index = history_index_payload(path)
    names = index["names"]
    assert [names.get(own) for own in helpers] == ["helper"] * 3
    assert names["lead_1a2b3c4d"] == "lead"
    assert {names.get(target, target) for target in index["viewer_agents"]} == {
        "lead",
        "helper",
        "other",
    }

    for name in ("scribe", ""):
        llm = ScriptedLLM(["Still here."])
        async with Terrarium(session_dir=folder) as engine:
            await engine.adopt_session(str(path), llm=llm)
            helper = engine.get_creature(helpers[-1])
            assert len(await kept(helper)) == 3
            if name:
                rename_creature(engine, helper, name)
            await helper.agent.run("Go on")
            assert "You are helper." in str(llm.call_log)
            assert helper.agent.creature_info().name == "helper"
            assert len(await kept(helper)) == 3


@pytest.fixture(autouse=True)
def _closed_index():
    yield
    close_session_index()
