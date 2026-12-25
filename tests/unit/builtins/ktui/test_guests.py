"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.guests`."""

import asyncio
import time
from types import SimpleNamespace

import pytest

import kohakuterrarium.builtins.ktui.guests as mod
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError

URL = "http://127.0.0.1:8001"
CODE = "aaaa-bbbb-cccc-dddd"
INTO_SESSION = "connect:session"
TEXT = f"Join:\n\nkt-link join {CODE} --at {URL}\n"


class _Engine:
    """A server with one guest here, one away and one unused invitation."""

    here = "s1"

    def __init__(self):
        self.calls = []
        self.error = None
        row = {"privileged": False}
        self.guests_ = [
            {**row, "guest_id": "g1", "name": "claude", "here": True, "waiting": True},
            {**row, "guest_id": "g2", "name": "codex", "here": False},
        ]
        self.open_ = [{"guest_id": "i1", "privileged": True, "expires_at": time.time()}]
        self.manageable = True

    async def guests(self, everywhere=False):
        if self.error:
            raise self.error
        return {
            "guests": list(self.guests_),
            "invitations": list(self.open_),
            "manageable": self.manageable,
        }

    async def invite_guest(self, privileged):
        self.calls.append(("invite", privileged))
        made = {"guest_id": "i2", "privileged": privileged, "expires_at": time.time()}
        self.open_.append(made)
        return {**made, "code": CODE, "text": TEXT}

    async def invite_manager(self):
        self.calls.append(("invite", "whole KT"))
        made = {"guest_id": "i3", "whole_kt": True, "expires_at": time.time()}
        self.open_.append(made)
        return {**made, "code": CODE, "text": TEXT}

    async def remove_manager(self, guest_id):
        self.calls.append(("remove from KT", guest_id))

    async def remove_guest(self, guest_id, session_id=""):
        self.calls.append(("remove", guest_id))

    async def outside_record(self, symbiont_id):
        return []

    async def refresh(self):
        self.calls.append("read again")


class _Shell:
    """Dialogs answered from ``answers`` in turn; with none left the last one stays open."""

    def __init__(self, *answers, engine=None):
        self.engine = engine or _Engine()
        self.answers = list(answers)
        self.entries = {}
        self.asked, self.said, self.copied = [], [], []
        self.app = self
        self.kt = SimpleNamespace(refused=lambda exc: self.notify(exc.detail, "error"))
        self.guests = mod.Guests(self)
        self.guests.calls = self.engine

    def notify(self, text, level):
        self.said.append((text, level))

    def copy(self, text):
        self.copied.append(text)

    def sync_creatures(self):
        self.engine.calls.append("shown again")

    async def panel(self, spec):
        self.asked.append(spec)
        if not self.answers:
            await asyncio.Event().wait()
        return self.answers.pop(0)


@pytest.fixture(autouse=True)
def _quick(monkeypatch):
    monkeypatch.setattr(mod, "LOOKS_EVERY", 0.01)


async def _until(check):
    for _ in range(300):
        if check():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("never happened")


async def test_a_session_that_is_not_saved_is_not_offered_to_the_server():
    shell = _Shell(INTO_SESSION, "close")
    shell.engine.here = ""
    shell.focused = SimpleNamespace(agent=None)
    await shell.guests.open()
    listed, card = shell.asked
    assert [i["value"] for i in listed.items][3:] == [
        "connect:creature",
        INTO_SESSION,
        "connect:whole-kt",
    ]
    assert "kt ui --daemon" in card.body
    assert [action["id"] for action in card.actions] == ["close"]


async def test_a_team_in_ktui_itself_gets_a_creature_without_a_server():
    shell = _Shell(None)
    shell.engine.here = ""
    shell.engine.error = RemoteError("no server")
    await shell.guests.open()
    assert shell.said == [("no server", "error")]
    values = [i["value"] for i in shell.asked[0].items]
    assert values == ["connect:creature", INTO_SESSION]


async def test_the_list_has_both_kinds_and_who_was_invited():
    shell = _Shell(None)
    await shell.guests.open()
    rows = {i["value"]: (i["label"], i["detail"]) for i in shell.asked[0].items}
    assert list(rows)[:3] == ["guest:g1", "guest:g2", "invitation:i1"]
    ways = ["connect:creature", "connect:session", "connect:whole-kt"]
    assert list(rows)[3:] == ways
    assert rows["guest:g1"][0] == "◇ claude"
    assert "in this session · normal · waits for messages" in rows["guest:g1"][1]
    assert "away" in rows["guest:g2"][1]
    assert "privileged · until" in rows["invitation:i1"][1]
    assert shell.engine.calls == []


@pytest.mark.parametrize("kind", ["normal", "privileged"])
async def test_the_invitation_has_the_rights_that_were_chosen(kind):
    shell = _Shell(INTO_SESSION, kind, "close")
    await shell.guests.open()
    assert shell.engine.calls == [("invite", kind == "privileged")]
    assert TEXT in shell.asked[2].body
    assert kind in shell.asked[2].title


async def test_one_is_invited_to_manage_the_whole_kt():
    shell = _Shell("connect:whole-kt", "close")
    await shell.guests.open()
    assert shell.engine.calls == [("invite", "whole KT")]
    assert TEXT in shell.asked[1].body
    assert "manages KT" in shell.asked[1].title


async def test_a_server_nobody_can_manage_offers_only_the_session():
    shell = _Shell(None)
    shell.engine.manageable = False
    await shell.guests.open()
    values = [i["value"] for i in shell.asked[0].items]
    assert values[-2:] == ["connect:creature", "connect:session"]


async def test_one_that_manages_kt_is_taken_out_of_kt():
    shell = _Shell("guest:m1", "remove")
    row = {"guest_id": "m1", "name": "claude", "here": False, "whole_kt": True}
    shell.engine.guests_.append(row)
    await shell.guests.open()
    assert ("remove from KT", "m1") in shell.engine.calls
    assert not [c for c in shell.engine.calls if c[0] == "remove"]


async def test_copying_keeps_the_card_and_takes_the_text_that_is_shown():
    shell = _Shell(INTO_SESSION, "normal", "copy", None)
    await shell.guests.open()
    assert shell.copied == [TEXT]
    assert len(shell.asked) == 4


async def test_the_card_closes_when_the_agent_has_joined():
    shell = _Shell(INTO_SESSION, "normal")
    engine = shell.engine
    task = asyncio.create_task(shell.guests.open())
    await _until(lambda: len(shell.asked) == 3)
    # a server that is away for a moment and another invitation being used change nothing
    engine.error = RemoteError("server not reachable")
    await asyncio.sleep(0.05)
    engine.error = None
    engine.open_ = [i for i in engine.open_ if i["guest_id"] != "i1"]
    await asyncio.sleep(0.05)
    assert not task.done()
    engine.open_ = []
    await asyncio.wait_for(task, 5)
    assert engine.calls[1:] == ["read again", "shown again"]
    assert shell.said == []


async def test_an_unused_invitation_is_taken_back():
    shell = _Shell("invitation:i1")
    await shell.guests.open()
    assert ("remove", "i1") in shell.engine.calls
    assert shell.said == [("the invitation is taken back", "success")]


async def test_what_the_server_refuses_is_said():
    shell = _Shell(INTO_SESSION, "normal")
    shell.engine.error = RemoteError("session 'x' is not open", 404)
    await shell.guests.open()
    assert shell.said == [("session 'x' is not open", "error")]
    assert shell.asked == []


def test_since_when_it_does_not_listen():
    since = time.mktime((2026, 1, 5, 9, 7, 0, 0, 0, -1))
    deaf = {"last_seen": 0, "waiting": False, "deaf_since": since}
    assert mod.presence({**deaf, "waiting": True}) == "waits for messages"
    assert mod.presence(deaf) == "not listening since 2026-01-05 09:07"
    assert mod.presence({**deaf, "works": True}) == "busy since 2026-01-05 09:07"
    assert mod.presence({**deaf, "deaf_since": time.time()}).count("-") == 0
