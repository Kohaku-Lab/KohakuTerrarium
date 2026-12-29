"""A team that is killed after any write: nothing is lost, told twice or misplaced.

After a kill only the files count, so a copy of them after every write is each state
that a kill can leave. Every copy is brought back as a server does it, goes on to its
end, and is held against what the user and the senders knew when it was made.
"""

import asyncio
from collections import Counter
from functools import partial

import pytest

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.results import HistoryFilter
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.duplicates import (
    dedupe_adjacent_duplicate_events,
)
from kohakuterrarium.studio.node.sessions.changing.rereading import reread_session
from kohakuterrarium.terminal.ktui.history.turns import part_of, read_part
from kohakuterrarium.terrarium.creature.kept_inputs import KeptInput
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.sessions.any_moment import Moments
from tests.helpers.waiting import wait_until
from tests.helpers.creatures.watched_team import (
    TOKEN,
    WORDS,
    TeamModel,
    World,
    text_of,
    write_team,
)

pytestmark = pytest.mark.timeout(300)

PARTS = 3
INPUTS = ("user_input", "user_input_injected", "inbound_message")
RESULTS = ("tool_result", "background_result", "subagent_result", "widget_close")
SHOWN = frozenset({*INPUTS, *RESULTS[:3], "text", "slip"})


async def _play(world, moments, go, one_by_one=False) -> None:
    """The session: each thing arrives while the creature is in another state.

    ``one_by_one``: what is written from the end of the command on is committed row by
    row.
    """

    async def typed(text):
        moments.saw(("sent", text))
        await world.type(text)
        moments.saw(("ada", *TOKEN.findall(text)))

    async def told(text):
        await world.tell_all(text)
        for name in ("ada", "bob"):
            moments.saw((name, *TOKEN.findall(text)))

    async def said(what):
        await wait_until(lambda: what in str(world.client.frames), what=what)

    await typed("Do it ~U1~")
    await told("hey ~C1~")
    await typed("and ~U2~")
    await world.asked("~Q1~")
    await told("so ~C2~")
    assert world.answer("~A1~")
    await said("w010")
    await told("mid ~C3~")
    await typed("mid ~U3~")
    await world.asked("~Q2~")
    # The background command ends.
    moments.one_by_one = one_by_one
    moments.saw(("nobody", "~B1~ ends"))
    go.write_text("go")
    await wait_until(
        lambda: "~U3~" in text_of(world.heard(world.ada), "assistant"), what="U3"
    )
    assert world.answer("~A2~")
    await told("late ~C4~")
    await typed("late ~U4~")
    await world.rest()


async def _go_on(world, known) -> list:
    """What a page and its user do after a restart; the list of what ada must read.

    The user has everybody go on; the page sends again what was not confirmed; the user
    answers what is open and says one thing more to each.
    """
    await world.go_on()
    await world.rest()
    sent = [text for who, text in known if who == "sent"]
    for text in sent:
        if ("ada", *TOKEN.findall(text)) not in known:
            await world.type(text)
    await world.rest()
    number = 0
    while world.answer(f"~X{number}~"):
        number += 1
        await world.rest()
    await world.tell_all("last ~C9~")
    await world.type("last ~U9~")
    await world.rest()
    typed = [*sent, "last ~U9~", "last ~C9~"]
    return [("ada", *TOKEN.findall(text)) for text in typed]


def _tokens(rows) -> Counter:
    rows = dedupe_adjacent_duplicate_events(list(rows))
    return Counter(
        (row["type"], row.get("turn_index"), token)
        for row in rows
        if row["type"] in SHOWN
        for token in TOKEN.findall(str(row))
    )


async def _shown_wrong(world, creature, rows) -> list[str]:
    """How the page, ktui and ``kt history`` differ from the log ``rows``."""
    wrong, log = [], _tokens(rows)
    page = await world.service.chat_history_page(
        creature.creature_id, stream="events", limit=2000
    )
    assert not page["history_page"]["has_older"]
    store, name = creature.agent.session_store, creature.name
    drawn = await store.run(read_part, store, name, None) or part_of(rows)
    for where, events in (("page", page["events"]), ("ktui", drawn.events)):
        there = _tokens(events)
        if differs := (log - there) + (there - log):
            wrong.append(f"the {where} differs in {dict(differs)}")
    history = await store.run(history_beside, store.path, store)
    try:
        await store.run(history.update, name)
        for token in {token for _, _, token in log}:
            wanted = HistoryFilter.of(agent=name)
            search = partial(history.search, token.strip("~"), mode="fts", k=20)
            found = await store.run(partial(search, wanted=wanted))
            if not any(token in one.content for one in found):
                wrong.append(f"kt history does not find {token}")
    finally:
        history.close()
    return wrong


def _read_wrong(name, heard, rows, known) -> list[str]:
    """What ``name`` did not read, or read or did twice."""
    given = Counter(TOKEN.findall(text_of(heard, "user", "tool")))
    wanted = {token for who, token in known if who == name}
    wrong = [f"{name} never read {token}" for token in sorted(wanted - given.keys())]
    for row in rows:
        if row["type"] in RESULTS:
            told = [one for one in TOKEN.findall(str(row)) if not one.startswith("~Q")]
            missing = [one for one in told if one not in given]
            wrong += [f"{name} was not told {row['type']} {one}" for one in missing]
    ends = [row for row in rows if row["type"] in RESULTS and "~B1~" in str(row)]
    wrong += [f"{name} was told {len(ends)} times of the end of ~B1~"] * (len(ends) > 1)
    # The answer to the command shows what it has printed so far, and may have it all.
    questions = ("~Q1~", "~Q2~", "~B1~")
    wrong += [
        f"{name} read {token} {times} times"
        for token, times in given.items()
        if times > 1 and token not in questions
    ]
    calls = [row for row in rows if row["type"] in ("tool_call", "subagent_call")]
    made = Counter(str(row.get("args") or row.get("task")) for row in calls)
    wrong += [f"{name} called twice: {call}" for call, n in made.items() if n > 1]
    if name == "ada" and "~U1~" in given:
        said = text_of(heard, "assistant").split()
        if [word for word in said if word in WORDS] != WORDS:
            wrong.append("the long text is not whole, or has words twice")
        lost = [one for one in ("~M1~", "~M2~", "~E1~") if one not in given]
        # The command ended, or it is told that it was killed.
        killed = "tool `bash`" in text_of(heard, "user")
        lost += [] if killed or "~B1~" in given else ["~B1~"]
        wrong += [f"ada knows nothing of {token}" for token in lost]
    return wrong


def _turns_wrong(name, rows) -> list[str]:
    wrong, last, taken = [], 0, {}
    for row in rows:
        turn = row.get("turn_index") or last
        if turn < last:
            wrong.append(f"{name} has {row['type']} of turn {turn} after turn {last}")
        last = turn
        for token in TOKEN.findall(str(row.get("content"))):
            if row["type"] in INPUTS:
                taken[token] = turn
            elif row["type"] == "text" and taken.get(token, turn) != turn:
                wrong.append(f"{token} of turn {taken[token]} is answered in {turn}")
    return wrong


def _is_sent(row) -> bool:
    """Whether ``row`` told its creature that its direct message was delivered."""
    is_sending = row["type"] == "tool_result" and row.get("name") == "group_send"
    return is_sending and "delivered" in str(row.get("output"))


def _ended_text(rows) -> str:
    """What the turns that came to their end said."""
    ends = [at for at, row in enumerate(rows) if row["type"] == "processing_end"]
    over = rows[: ends[-1]] if ends else []
    answers = (row["message"] for row in over if row["type"] == "assistant_message")
    return text_of(answers, "assistant")


async def _wrong(world, known) -> list[str]:
    wrong, ended = [], ""
    for creature in (world.ada, world.bob):
        name, store = creature.name, creature.agent.session_store
        rows = await store.run(store.get_events, name)
        if any(_is_sent(row) for row in rows):
            known = [*known, ("bob", "~G1~")]
        ended = _ended_text(rows)
        wrong += _read_wrong(name, world.heard(creature), rows, known)
        wrong += _turns_wrong(name, rows)
        wrong += await _shown_wrong(world, creature, rows)
    ada = text_of(world.heard(world.ada), "user")
    lost = [token for token in TOKEN.findall(ended) if token not in ada]
    return wrong + [f"ada never heard {token} of bob" for token in lost]


ROW_BY_ROW = ("row by row", "row by row, in text")
FROM_THE_START = "event by event, from the first word"


@pytest.mark.parametrize(
    "part", [*range(PARTS), "killed again", *ROW_BY_ROW, FROM_THE_START]
)
async def test_a_kill_after_any_write(part, tmp_path, monkeypatch):
    home, work = tmp_path / "kt", tmp_path / "work"
    home.mkdir()
    work.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    # The restart reads what the calls gave in the way that is harder to pair.
    in_text = part in ("killed again", ROW_BY_ROW[1])
    tool_format = "bracket" if in_text else "native"
    go = work / "go"
    nap = f"until [ -f '{go.as_posix()}' ]; do sleep 0.05; done; echo ~B1~"
    install_llm_seam(monkeypatch, partial(TeamModel, nap, tool_format))
    moments = Moments(home, monkeypatch)
    world = World(home)
    await world.start(write_team(tmp_path / "recipe", tool_format), work)
    moments.begin(tmp_path / "copies")
    moments.each_event = part == FROM_THE_START
    try:
        await _play(world, moments, go, one_by_one=part in ROW_BY_ROW)
    finally:
        moments.end()
        await world.end()

    def states(of: str = "") -> list:
        copies = enumerate(zip(moments.copies, moments.wrote))
        return [
            (f"{of}{n} [{wrote[:120]}]", copy, moments.known_at(n))
            for n, (copy, wrote) in copies
        ]

    if part == "killed again":
        # A command, a half-written text, a message and an input: all are open here.
        full = next(one for one in states() if ("ada", "~U3~") in one[2])
        moments.go_back(full[1])
        world = World(home)
        moments.begin(tmp_path / "again")
        for what in full[2]:
            moments.saw(what)
        try:
            await world.restore()
            await world.rest()
        finally:
            moments.end()
            await world.end()
        killed = states(f"{full[0]}, then ")
    elif part in ROW_BY_ROW:
        # Until the creature has read how the command ended.
        killed = [one for one in states() if ("nobody", "~B1~ ends") in one[2]][:25]
    elif part == FROM_THE_START:
        # Until the creature has begun its first calls.
        killed = states()[:16]
    else:
        killed = states()[part::PARTS]

    found = []
    for name, copy, known in killed:
        moments.go_back(copy)
        world = World(home)
        try:
            await world.restore()
            await world.rest()
            wrong = await _wrong(world, known + await _go_on(world, known))
        except AssertionError as error:
            wrong = [str(error)]
        await world.end()
        found += [f"{name}: {one}" for one in wrong]
    assert not found, "\n".join(found)
    assert len(killed) > 15


def _cut_between_its_rows(copies, token) -> int:
    """Take the row that the model reads from the first of ``copies`` that has ``token``
    in one, as a KT left it that wrote the two rows one after the other."""
    for n, copy in enumerate(copies):
        for path in copy.rglob("*.kohakutr"):
            store = SessionStore(str(path))
            try:
                for seq, row in store.get_events_with_seqs("ada", 0, 999).items():
                    if row["type"] == "user_message" and token in str(row["content"]):
                        del store.events[f"ada:e{seq:06}"]
                        return n
            finally:
                store.close(update_status=False)
    raise AssertionError(f"nobody read {token}")


@pytest.mark.parametrize("token", ["~U1~", "~A2~"])
async def test_a_message_with_only_the_row_for_the_user_is_read_once(
    token, tmp_path, monkeypatch
):
    """The file is of an older KT that was killed as a message, or an answer, opened
    its turn; it is started twice."""
    home, work = tmp_path / "kt", tmp_path / "work"
    home.mkdir()
    work.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    install_llm_seam(monkeypatch, partial(TeamModel, "echo ~B1~", "native"))
    moments = Moments(home, monkeypatch)
    world = World(home)
    await world.start(write_team(tmp_path / "recipe", "native"), work)
    moments.begin(tmp_path / "copies")
    await world.type("Do it ~U1~")
    await world.asked("~Q1~")
    if token == "~A2~":
        assert world.answer("~A1~")
        await world.asked("~Q2~")
        await world.rest()
        assert world.answer(token)
        await world.rest()
    moments.end()
    await world.end()

    moments.go_back(moments.copies[_cut_between_its_rows(moments.copies, token)])
    for _ in range(2):
        world = World(home)
        await world.restore()
        await world.rest()
        await world.go_on()
        await world.rest()
        said = world.ada.agent.controller.conversation.to_messages()
        assert text_of(said, "user").count(token) == 1
        await world.end()


async def test_a_session_is_not_loaded_again_while_an_answer_is_written_down(
    tmp_path, monkeypatch
):
    """The question is closed then and nobody has read the answer yet."""
    home, work = tmp_path / "kt", tmp_path / "work"
    home.mkdir()
    work.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    install_llm_seam(monkeypatch, partial(TeamModel, "echo ~B1~", "native"))
    world = World(home)
    await world.start(write_team(tmp_path / "recipe", "native"), work)
    await world.type("Do it ~U1~")
    await world.asked("~Q1~")
    assert world.answer("~A1~")
    await world.asked("~Q2~")
    await world.rest()
    written, take = asyncio.Event(), KeptInput.take

    async def slowly(kept):
        await written.wait()
        return await take(kept)

    monkeypatch.setattr(KeptInput, "take", slowly)
    assert world.answer("~A2~")
    with pytest.raises(ConflictError):
        await reread_session(world.service, session_id=world.ada.graph_id)
    written.set()
    await world.rest()
    assert "~A2~" in text_of(world.heard(world.ada), "assistant")
    await world.end()
