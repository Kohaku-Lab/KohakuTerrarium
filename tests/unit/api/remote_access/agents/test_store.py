"""The tokens of allowed agents: lost answers, old ones, other addresses, a bad file."""

import pytest

from kohakuterrarium.api.remote_access.agents.store import ACCESS_SECONDS, AgentStore

HERE = "https://a.example"
CLIENT = {"client_id": "c1", "redirect_uris": ["https://b.example/back"]}


@pytest.fixture
def now():
    return [1000.0]


@pytest.fixture
def store(tmp_path, now):
    return AgentStore(tmp_path / "agents.json", lambda: now[0])


def _signs_in(store, **client):
    return store.add("Claude", HERE, client={**CLIENT, **client}, host="b.example")


def test_a_renewal_whose_answer_was_lost_can_be_asked_for_again(store, now):
    agent, first = _signs_in(store)
    for lost in range(3):
        # The agent never saw these, so it comes with the token it has.
        assert store.by_refresh(first.refresh, HERE).id == agent.id
        _, second = store.renew(agent.id, first.refresh)
    now[0] += ACCESS_SECONDS + 1
    _, third = store.renew(agent.id, second.refresh)
    assert store.by_refresh(second.refresh, HERE), "the answer may be lost here too"
    assert store.by_refresh(first.refresh, HERE) is None

    used = store.by_access(third.access, HERE)
    assert store.note_use(used)
    store.keep_use(used)
    assert store.by_refresh(second.refresh, HERE) is None
    assert store.by_refresh(third.refresh, HERE).id == agent.id


def test_a_token_ends_and_counts_at_its_own_address_only(store, now, tmp_path):
    _, tokens = _signs_in(store)
    key = store.add_key("Script", HERE).key
    elsewhere = "https://other.example"
    assert store.by_access(tokens.access, HERE) and store.by_key(key, HERE)
    assert store.by_access(tokens.access, elsewhere) is None
    assert store.by_refresh(tokens.refresh, elsewhere) is None
    assert store.by_key(key, elsewhere) is None
    assert store.by_key("", HERE) is None and store.by_access("", HERE) is None
    assert tokens.access not in (tmp_path / "agents.json").read_text()
    now[0] += ACCESS_SECONDS + 1
    assert store.by_access(tokens.access, HERE) is None


def test_the_first_use_is_known_after_a_restart(store, tmp_path, now):
    agent = store.add_key("Script", HERE)
    now[0] += 5
    assert store.note_use(agent)
    store.keep_use(agent)
    (kept,) = AgentStore(tmp_path / "agents.json").all()
    assert kept.used_at > kept.added_at
    # The next ones are written now and then only.
    assert not store.note_use(agent)


def test_a_published_identity_can_belong_to_two_people(store):
    published = {"client_id": "https://chatgpt.com/id.json"}
    first, second = _signs_in(store, **published), _signs_in(store, **published)
    assert [agent.name for agent in store.all()] == ["Claude", "Claude 2"]
    store.remove(second[0].id)
    assert store.by_access(first[1].access, HERE)
    # One that registered itself is the same one when it comes back.
    assert _signs_in(store)[0].id == _signs_in(store)[0].id


def test_nobody_gets_in_with_a_damaged_list(tmp_path, store):
    _, tokens = _signs_in(store)
    (tmp_path / "agents.json").write_text('{"agents": [{"id": 1}], "clients": []}')
    fresh = AgentStore(tmp_path / "agents.json")
    assert fresh.all() == [] and fresh.by_access(tokens.access, HERE) is None
