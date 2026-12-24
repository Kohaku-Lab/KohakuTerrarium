"""What a person changed in a ``<ui>`` block of a reply: whose it is, kept and told on."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.kt_ui import inline_state as mod
from kohakuterrarium.builtins.kt_ui.inline_state import (
    InlineUiStates,
    block_hash,
    block_ids,
)
from kohakuterrarium.llm.message import TextPart
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.output import OutputRecorder

BLOCK = '<ui><state people={3} note=""/><slider bind="people" min={1} max={9}/></ui>'
REPLY = f"Here:\n\n{BLOCK}\n\nAnd again:\n{BLOCK}\n"
FIRST, SECOND = (block for block, _ in block_ids(REPLY))
FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "kt_ui_markup.json"


class _Recorder(OutputRecorder):
    def __init__(self):
        super().__init__()
        self.told = []

    async def on_widget(self, event):
        self.told.append((event.type, event.payload))


class _Session:
    """A stored session of one creature, and the states of its blocks."""

    def __init__(self, path):
        self.store = SessionStore(path)
        self.sender, self.other = _Recorder(), _Recorder()
        router = OutputRouter(self.sender)
        router.add_secondary(self.other)
        self.states = InlineUiStates(router)
        config = SimpleNamespace(name="creature")
        self.states.bind_agent(SimpleNamespace(config=config, session_store=self.store))

    def reply(self, content, turn=1, branch=1):
        message = {"role": "assistant", "content": content}
        self.store.append_event(
            "creature",
            "assistant_message",
            {"message": message},
            turn_index=turn,
            branch_id=branch,
        )

    def recorded(self, state, branch=1):
        row = {"ui_turn": 1, "ui_branch": branch, "block": FIRST, "state": state}
        self.store.append_event("creature", "inline_ui_state", row)


@pytest.fixture
def session(tmp_path):
    session = _Session(tmp_path / "s.kohakutr")
    session.reply(REPLY)
    yield session
    session.store.close()


def test_the_name_of_a_block_is_the_one_the_web_page_gives_it():
    assert block_hash("") == "811c9dc5"
    assert block_hash("a") == "e40c292c"
    assert block_hash("é") != block_hash("e")
    assert [FIRST, SECOND] == [f"{block_hash(BLOCK)}.{n}" for n in (0, 1)]
    for case in json.loads(FIXTURE.read_text(encoding="utf-8"))["split"]:
        closed = [s for s in case["segments"] if s["kind"] == "ui" and s["closed"]]
        assert [source for _, source in block_ids(case["text"])] == [
            segment["source"] for segment in closed
        ], case["name"]


async def test_a_change_is_kept_for_its_block_and_told_to_the_others(session):
    states, sender, other = session.states, session.sender, session.other
    change = {"people": 5, "ghost": 1}
    assert states.submit(1, 1, FIRST, change, source=sender) == "accepted"
    await asyncio.sleep(0)
    where = {"ui_turn": 1, "ui_branch": 1, "block": FIRST}
    assert other.told == [("inline_ui_state", {**where, "state": {"people": 5}})]
    assert sender.told == []
    states.submit(1, 1, FIRST, {"note": "hi"})
    states.submit(1, 1, SECOND, {"people": 7})
    assert states.get(1, 1, FIRST) == {"people": 5, "note": "hi"}
    assert states.get(1, 1, SECOND) == {"people": 7}

    # another answer to the same message starts anew
    session.reply(REPLY, branch=2)
    assert states.get(1, 2, FIRST) is None
    assert states.submit(1, 2, FIRST, {"people": 6}) == "accepted"
    assert states.get(1, 1, FIRST)["people"] == 5


async def test_how_the_parts_are_shown_is_kept_part_by_part(session):
    sort = {"root.children[0]": {"sort": "price", "desc": True}}
    tree = {"root.children[1]": {"open": ["src"]}}
    session.states.submit(1, 1, FIRST, {"__ui": sort})
    session.states.submit(1, 1, FIRST, {"people": 2, "__ui": tree})
    kept = {"people": 2, "__ui": {**sort, **tree}}
    assert session.states.get(1, 1, FIRST) == kept
    await asyncio.sleep(0)
    assert session.other.told[-1][1]["state"] == kept


@pytest.mark.parametrize(
    "turn, branch, block, state, answer",
    [
        (2, 1, FIRST, {"people": 1}, "unknown"),
        (1, 2, FIRST, {"people": 1}, "unknown"),
        (1, 1, "deadbeef.0", {"people": 1}, "unknown"),
        (1, 1, "not-an-id", {"people": 1}, "unknown"),
        ("1", 1, FIRST, {"people": 1}, "unknown"),
        (1, 1, FIRST, ["people"], "dropped"),
        (1, 1, FIRST, {"ghost": 1}, "dropped"),
        (1, 1, FIRST, {"note": "x" * 100}, "dropped"),
        (1, 1, FIRST, {"__ui": "x"}, "dropped"),
        (1, 1, FIRST, {"__ui": {"has space": {}, "root": "no", 3: {}}}, "dropped"),
        (1, 1, FIRST, {"__ui": {"root": {"filter": "x" * 100}}}, "dropped"),
        (1, 1, FIRST, {"__ui": {f"a[{n}]": {} for n in range(3)}}, "dropped"),
    ],
)
async def test_what_is_no_change_of_a_block_is_not_kept(
    session, monkeypatch, turn, branch, block, state, answer
):
    monkeypatch.setattr(mod, "MAX_STATE_BYTES", 64)
    monkeypatch.setattr(mod, "MAX_UI_ENTRIES", 2)
    assert session.states.submit(turn, branch, block, state) == answer
    await asyncio.sleep(0)
    assert session.other.told == [] and session.states.get(1, 1, FIRST) is None


async def test_a_block_beside_a_broken_one_and_in_parts_of_a_message(session):
    broken = "<ui><card><text>x</card></ui>"
    session.reply([{"type": "text", "text": REPLY + broken}], turn=3)
    assert session.states.submit(3, 1, FIRST, {"people": 2}) == "accepted"
    broken_id = f"{block_hash(broken)}.0"
    assert session.states.submit(3, 1, broken_id, {"x": 1}) == "unknown"


async def test_the_last_recorded_state_comes_back(session):
    states = session.states
    session.recorded({"people": 2})
    session.recorded({"people": 8})
    assert states.get(1, 1, FIRST) == {"people": 8}
    states.submit(1, 1, FIRST, {"note": "kept"})
    assert states.get(1, 1, FIRST) == {"people": 8, "note": "kept"}
    # one recorded beside the service is read when told
    assert states.get(1, 2, FIRST) is None
    session.recorded({"people": 4}, branch=2)
    states.look_again()
    assert states.get(1, 2, FIRST) == {"people": 4}


async def test_without_a_stored_session_the_conversation_is_looked_through():
    parts = [TextPart(text="intro "), TextPart(text=REPLY)]
    message = SimpleNamespace(role="assistant", content=parts)
    conversation = SimpleNamespace(get_messages=lambda: [message])
    agent = SimpleNamespace(
        config=SimpleNamespace(name="creature"),
        session_store=None,
        controller=SimpleNamespace(conversation=conversation),
    )
    states = InlineUiStates(OutputRouter(_Recorder()))
    assert states.submit(9, 9, FIRST, {"people": 3}) == "unknown"
    states.bind_agent(agent)
    assert states.submit(9, 9, FIRST, {"people": 3}) == "accepted"
    assert states.get(9, 9, FIRST) == {"people": 3}
