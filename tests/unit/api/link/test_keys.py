"""Invitations work once and for ten minutes; only hashes are stored."""

import threading

import pytest

from kohakuterrarium.api.link import keys as keys_mod
from kohakuterrarium.api.link.keys import INVITATION_LASTS, LinkKeys


@pytest.fixture
def keys(tmp_path):
    return LinkKeys(tmp_path / "link.db")


def invite(keys, graph_id="g1", session_name="s1", **kwargs):
    return keys.invite(
        graph_id=graph_id,
        session_name=session_name,
        **{"privileged": False, **kwargs},
    )


def test_a_code_becomes_a_key_once(keys):
    code, link = invite(keys, privileged=True, user_id=7)
    key, accepted = keys.accept(code)
    assert accepted == link
    assert keys.accept(code) is None
    held = keys.find(key)
    assert (held.guest_id, held.privileged, held.user_id) == (link.guest_id, True, 7)
    assert not held.is_invitation


def test_a_code_may_be_typed_by_hand(keys):
    code, _ = invite(keys)
    assert keys.accept(f"  {code.upper().replace('-', ' ')} ") is not None


def test_a_code_starts_with_a_letter(keys, monkeypatch):
    monkeypatch.setattr(keys_mod.secrets, "choice", lambda letters: letters[-1])
    assert invite(keys)[0] == "z999-9999-9999-9999"


def test_one_code_used_by_two_at_once_gives_one_key(keys):
    code, _ = invite(keys)
    found = []
    threads = [
        threading.Thread(target=lambda: found.append(keys.accept(code)))
        for _ in range(8)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len([f for f in found if f is not None]) == 1


def test_an_old_code_is_void_and_a_key_does_not_age(keys, monkeypatch):
    code, _ = invite(keys)
    key, _ = keys.accept(invite(keys)[0])
    now = keys_mod.time.time() + INVITATION_LASTS + 1
    monkeypatch.setattr(keys_mod.time, "time", lambda: now)
    assert keys.accept(code) is None
    assert keys.find(key) is not None
    assert len(keys.of_session("g1", "s1")) == 1


def test_a_code_works_again_after_joining_failed(keys):
    code, _ = invite(keys)
    key, link = keys.accept(code)
    keys.give_back(code, link)
    assert keys.find(key) is None
    assert keys.accept(code) is not None


def test_neither_code_nor_key_opens_as_the_other(keys):
    code, _ = invite(keys)
    assert keys.find(code) is None
    key, _ = keys.accept(code)
    assert keys.accept(key) is None


def test_secrets_are_not_in_the_file(keys, tmp_path):
    code, _ = invite(keys)
    key, _ = keys.accept(code)
    second, _ = invite(keys)
    stored = (tmp_path / "link.db").read_bytes()
    for secret in (key, code, second, code.replace("-", ""), second.replace("-", "")):
        assert secret.encode() not in stored


def test_guests_of_a_session_by_graph_or_by_name(keys):
    _, here = invite(keys)
    _, resumed = invite(keys, graph_id="g2")
    invite(keys, graph_id="g3", session_name="s3")
    invite(keys, graph_id="g4", session_name="")
    assert [li.guest_id for li in keys.of_session("g1", "s1")] == [
        here.guest_id,
        resumed.guest_id,
    ]
    # Sessions that record nothing have no name in common.
    assert keys.of_session("g9", "") == []
    keys.forget(here.guest_id)
    assert [li.guest_id for li in keys.of_session("g1", "s1")] == [resumed.guest_id]


def test_a_seat_is_remembered(keys):
    key, link = keys.accept(invite(keys)[0])
    keys.seated(link.guest_id, name="claude", graph_id="g5", session_name="s5")
    held = keys.find(key)
    assert (held.name, held.graph_id, held.session_name) == ("claude", "g5", "s5")


def test_accounts_with_sessions_of_one_name_do_not_see_each_others_guests(keys):
    _, hers = invite(keys, user_id=1)
    _, his = invite(keys, graph_id="g2", user_id=2)
    assert [li.guest_id for li in keys.of_session("g1", "s1", (1,))] == [hers.guest_id]
    assert [li.guest_id for li in keys.of_session("g2", "s1", (2,))] == [his.guest_id]
    assert keys.of_session("g1", "s1") == []
