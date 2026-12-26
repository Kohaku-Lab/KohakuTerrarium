"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.work.memory`: a creature here and
one in a server."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.memory.as_user import (
    agent_change_memory,
    agent_earlier,
    agent_memory,
)
from kohakuterrarium.core.memory.kept.notes import KeptHost, KeptNotes
from kohakuterrarium.core.memory.model import (
    CREATURE,
    KEPT,
    SESSION,
    TEAM,
    USER,
    subagent_author,
)
from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.terminal.ktui.pages.work.items import (
    KEPT_MEMORY,
    MEMORY,
    TEAM_MEMORY,
    groups,
)
from kohakuterrarium.terminal.ktui.pages.work.memory import Memory, NoteDetail
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.remote.proxies import RemoteAgent
from tests.helpers.creatures.team import join_team


class _Server:
    """The memory route of a server over a real memory."""

    session_id = "s"

    def __init__(self, agent):
        self.agent, self.error = agent, None

    async def get(self, path, **query):
        if path == "/api/sessions/s/creatures/c/memory/earlier":
            return {"texts": await agent_earlier(self.agent, **query)}
        assert path == "/api/sessions/s/creatures/c/memory"
        if self.error is not None:
            raise self.error
        return agent_memory(self.agent)

    async def put(self, path, body):
        assert path == "/api/sessions/s/creatures/c/memory"
        return await agent_change_memory(self.agent, **body)


@pytest.fixture(params=["here", "in a server"])
async def page(request, tmp_path):
    local = SimpleNamespace(
        scratchpad=Scratchpad(),
        session_store=None,
        config=SimpleNamespace(name="coder", memory={}, agent_path=None),
        executor=SimpleNamespace(_working_dir=tmp_path),
    )
    notes = local.scratchpad.notes
    quiet = KeptHost(changed=lambda *_: None, noticed=lambda *_: None)
    local.kept_notes = KeptNotes(local, notes, quiet)
    await local.kept_notes.refresh()
    notes.write("plan", "one\ntwo", CREATURE)
    notes.write("found: it", "42", subagent_author("explore"))
    agent, sync = local, None
    if request.param != "here":
        agent = RemoteAgent(_Server(local), {"creature_id": "c", "name": "coder"})
        sync = agent.load_memory
        await sync()
    view = SimpleNamespace(
        name="coder",
        jobs={},
        finished=[],
        artifacts=[],
        traces=SimpleNamespace(items={}),
    )
    creature = SimpleNamespace(creature_id="c", agent=agent)
    answers, asked, said = [], [], []

    async def panel(spec):
        asked.append(spec)
        answer = answers.pop(0)
        return answer() if callable(answer) else answer

    drawn = []
    text = SimpleNamespace(update=lambda **props: drawn.append(props["value"]))
    doc = SimpleNamespace(add=lambda spec: drawn.append(spec.value) or text)
    shell = SimpleNamespace(
        entries={"c": SimpleNamespace(view=view, agent=agent, creature=creature)},
        interactions=SimpleNamespace(items=[]),
        elsewhere=SimpleNamespace(items=[], cut_off=[]),
        left_running=SimpleNamespace(rows=[], poll=lambda: None),
        panel=panel,
        app=SimpleNamespace(
            notify=lambda text, tone: said.append(text), add_document=lambda: doc
        ),
    )
    return SimpleNamespace(
        shell=shell, notes=notes, answers=answers, asked=asked, said=said, drawn=drawn,
        memory=Memory(shell), agent=agent, local=local, sync=sync, kept=local.kept_notes,
    )  # fmt: skip


async def test_notes_are_listed_the_newest_first_and_read_in_full(page):
    ((title, entries),) = groups(page.shell, [])
    assert title == MEMORY
    assert [(e.name, e.about, e.action) for e in entries] == [
        ("found: it", "42", "note:c:found: it"),
        ("plan", "one", "note:c:plan"),
    ]
    detail = NoteDetail(page.shell, page.memory, "c", "found: it")
    assert detail.facts().startswith("memory of coder · changed by sub-agent explore ")
    page.notes.write("found: it", "43", USER)
    if page.sync:
        await page.sync()
    detail.refresh()
    detail.refresh()
    assert page.drawn == ["42", "43"], "redrawn once, when it changed"
    assert "changed by you" in detail.facts()


async def test_a_note_is_edited_whole_and_deleted_from_its_menu(page):
    page.answers += ["one\ntwo\nthree"]
    await page.memory.edit("c", "plan")
    assert (page.asked[0].value, page.asked[0].multiline) == ("one\ntwo", True)
    note = page.notes.get("plan")
    assert (note.text, note.by) == ("one\ntwo\nthree", USER)

    page.answers += [None, "one\ntwo\nthree", "delete"]
    await page.memory.edit("c", "plan")
    await page.memory.edit("c", "plan")
    assert page.notes.get("plan") is note, "given up, or left as it was"
    await page.memory.menu("c", "plan")
    assert page.notes.get("plan") is None
    assert page.said == ["note saved", "note deleted"]


async def test_what_a_note_said_before_is_picked_and_saved_again(page):
    """A creature that rewrote a note took lines with it the user still needs."""
    page.answers += [None]
    await page.memory.menu("c", "plan")
    assert "earlier" not in [item["value"] for item in page.asked[-1].items]
    page.notes.write("found: it", "42, see Two", USER)
    page.notes.write("plan", "one\nThree", CREATURE)
    if page.sync:
        await page.sync()
    page.answers += ["earlier", 0, lambda: page.asked[-1].value]
    await page.memory.menu("c", "plan")
    assert [item["label"].split("  ")[1] for item in page.asked[-2].items] == ["two"]
    assert page.notes.get("plan").text == "one\ntwo"

    page.answers += ["one\nTwo", "one\nand Two", "one\nand Four"]
    for _ in range(3):
        await page.memory.edit("c", "plan")
    assert page.said[-1] == "'Two' still stands in: found: it"


@pytest.mark.parametrize("picked, kept", [("theirs", "NEW"), ("mine", "MINE")])
async def test_a_note_changed_during_the_edit_is_shown_first(page, picked, kept):
    def write_meanwhile():
        page.notes.write("plan", "NEW", CREATURE)
        return "MINE"

    page.answers += [write_meanwhile, picked]
    await page.memory.edit("c", "plan")
    assert "the creature changed it meanwhile: NEW" in page.asked[1].title
    assert page.notes.get("plan").text == kept


async def test_a_note_changed_by_the_user_elsewhere_is_named_so(page):
    def write_meanwhile():
        page.notes.write("plan", "NEW", USER)
        return "MINE"

    page.answers += [write_meanwhile, None]
    await page.memory.edit("c", "plan")
    assert "you changed it elsewhere meanwhile: NEW" in page.asked[1].title


async def test_a_note_is_kept_for_later_sessions_and_has_its_own_group(page):
    page.answers += [KEPT]
    await page.memory.menu("c", "plan")
    assert page.said == ["note kept for later sessions"]
    assert (page.notes.get("plan"), page.kept.get("plan").text) == (None, "one\ntwo")
    own, kept = groups(page.shell, [])
    assert [e.name for e in own[1]] == ["found: it"]
    assert (kept[0], [e.action for e in kept[1]]) == (KEPT_MEMORY, ["kept:c:plan"])
    detail = NoteDetail(page.shell, page.memory, "c", "plan", KEPT)
    assert detail.facts().startswith("kept · changed by you ")
    assert f"a file in {page.kept.place.path}, yours to open" in detail.facts()

    page.answers += [SESSION, KEPT]
    await page.memory.menu("c", "plan", KEPT)
    assert page.said[-1] == "note is now in this session only"
    assert (page.notes.get("plan").text, page.kept.get("plan")) == ("one\ntwo", None)
    await page.memory.menu("c", "plan")
    assert SESSION not in [item["value"] for item in page.asked[-1].items]

    page.answers += ["edit", "three", "delete"]
    await page.memory.menu("c", "plan", KEPT)
    assert all(item["value"] != KEPT for item in page.asked[-2].items)
    assert page.kept.get("plan").text == "three"
    await page.memory.menu("c", "plan", KEPT)
    assert page.kept.current() == {}


async def test_a_note_is_shared_with_the_team_only_when_there_is_one(page):
    page.answers += [None]
    await page.memory.menu("c", "plan")
    assert [item["value"] for item in page.asked[-1].items] == ["edit", KEPT, "delete"]
    team = join_team(page.local, page.notes, page.local)
    if page.sync:
        await page.sync()
    page.answers += [TEAM]
    await page.memory.menu("c", "plan")
    assert page.said == ["note shared with the team"]
    assert (page.notes.get("plan"), team.get("plan").text) == (None, "one\ntwo")
    own, shared = groups(page.shell, [])
    assert (shared[0], [e.action for e in shared[1]]) == (TEAM_MEMORY, ["team:c:plan"])
    detail = NoteDetail(page.shell, page.memory, "c", "plan", TEAM)
    assert detail.facts().startswith("shared with the team · changed by you ")
    page.answers += [KEPT]
    await page.memory.menu("c", "plan", TEAM)
    assert page.kept.get("plan").text == team.get("plan").text == "one\ntwo"


async def test_a_server_without_a_memory_has_no_notes(page):
    if page.sync is None:
        return
    before = page.agent.remote_memory
    page.agent.session.error = RemoteError("not found", 404)
    await page.sync()
    assert page.agent.remote_memory == before
