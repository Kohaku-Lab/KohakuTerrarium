"""``studio/usage``: the tokens of the last days, each once."""

import shutil
from datetime import datetime, timedelta

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.persistence.session_index.current import current_index
from kohakuterrarium.studio.persistence.viewer.rollups import graph_total_usage
from kohakuterrarium.studio.usage import recorded as reading
from kohakuterrarium.studio.usage.recorded import recorded, recorded_in, starter_in
from kohakuterrarium.studio.usage.spent import spent, start_of_day, used_since

NOW = datetime(2026, 12, 23, 15).astimezone()


@pytest.fixture(autouse=True)
def _no_index_left():
    yield
    close_session_index()


class Written:
    """A session file, written event by event."""

    def __init__(self, folder, name, creature="ann"):
        self.path = folder / f"{name}.kohakutr"
        self.creature = creature
        self.store = SessionStore(self.path)
        self.store.init_meta(name, "agent", "/p", "/w", [creature])

    def add(self, kind, *, days_ago=0, turn=1, creature="", **data):
        at = (NOW - timedelta(days=days_ago)).timestamp()
        who = creature or self.creature
        self.store.append_event(who, kind, {"ts": at, **data}, turn_index=turn)

    def close(self):
        self.store.close()
        return self.path


def _busy(folder, name="busy"):
    """A session with all that must not count twice."""
    one = Written(folder, name)
    one.add("session_info", model="gpt-6-sol", llm_name="codex/gpt-6-sol@reasoning=low")
    one.add("token_usage", prompt_tokens=600, completion_tokens=10)
    one.add("token_usage", prompt_tokens=400, completion_tokens=10)
    one.add("turn_token_usage", prompt_tokens=1000, completion_tokens=20)
    one.add("subagent_call", turn=2, job_id="j", model="claude-haiku-5-5")
    one.add("subagent_token_usage", turn=2, name="look", job_id="j", prompt_tokens=30)
    one.add("subagent_result", turn=2, name="look", job_id="j", prompt_tokens=70)
    one.add("token_usage", turn=2, prompt_tokens=5, cached_tokens=4)
    one.add("subagent_result", turn=2, name="look", job_id="j", carried=True)
    one.add("compact_complete", turn=2, llm_name="deepseek/v4", prompt_tokens=40)
    one.add("compact_skipped", turn=2, reason="too_short")
    helper = "ann:attached:side:1"
    one.add("turn_token_usage", creature=helper, prompt_tokens=8, cost_usd=0.5)
    return one


def test_the_sum_is_the_one_the_cost_page_shows(tmp_path):
    one = _busy(tmp_path)
    rows = recorded(one.store)
    shown = graph_total_usage(one.store)
    one.close()
    assert (
        sum(r.tokens_in for r in rows) == shown["tokens_in"] == 1000 + 70 + 5 + 40 + 8
    )
    assert sum(r.tokens_out for r in rows) == shown["tokens_out"] == 20
    for name in ("cost_usd", "covered_usd", "covered_tokens", "unpriced_tokens"):
        assert sum(r.costs[name] for r in rows) == pytest.approx(shown[name] or 0)
    assert {r.creature for r in rows} == {"ann"}
    assert {(r.what, r.tokens_in) for r in rows} == {
        ("", 1000),
        ("look", 70),
        ("", 5),
        ("compaction", 40),
        ("", 8),
    }
    assert {(r.model, r.tokens_in) for r in rows} >= {
        ("codex/gpt-6-sol", 1000),
        ("claude-haiku-5-5", 70),
        ("deepseek/v4", 40),
    }


def test_only_the_days_asked_for_and_today_alone(tmp_path):
    one = Written(tmp_path, "long")
    for days_ago, tokens in ((40, 1000), (7, 100), (6, 10), (0, 1)):
        one.add(
            "turn_token_usage", days_ago=days_ago, turn=tokens, prompt_tokens=tokens
        )
    one.close()
    assert spent([tmp_path], NOW).total().tokens == 11
    assert spent([tmp_path], NOW).total(start_of_day(NOW)).tokens == 1
    assert spent([tmp_path], NOW, 1).total().tokens == 1
    assert spent([tmp_path], NOW, 60).total().tokens == 1111


def test_looking_leaves_no_file_beside_a_session(tmp_path):
    path = _busy(tmp_path).close()
    before = {file.name for file in tmp_path.iterdir() if path.stem in file.name}
    assert spent([tmp_path], NOW).total().tokens
    assert before == {
        file.name for file in tmp_path.iterdir() if path.stem in file.name
    }


def test_what_studio_used_is_one_line(tmp_path):
    for name, tokens in (("own", 5), ("try", 10), ("keep", 20)):
        one = Written(tmp_path, name)
        one.add("turn_token_usage", prompt_tokens=tokens)
        if name != "own":
            mark = {"kind": "studio", "id": "/w/creatures/tea", "call": "trial"}
            one.store.meta["started_by"] = mark
        one.close()
    since = start_of_day(NOW)
    used = used_since([(tmp_path, None)], since, NOW, 7)
    assert used["tokens"] == 35
    lines = [(one["name"], one["tokens"]) for one in used["sessions"]]
    assert lines == [("", 30), ("own", 5)]
    assert used["sessions"][0]["title"] == "Studio"


def test_a_session_of_another_machine_counts(tmp_path):
    alone = _busy(tmp_path).close()
    tokens = spent([tmp_path], NOW).total().tokens
    (tmp_path / "mirror").mkdir()
    shutil.move(alone, tmp_path / "mirror" / alone.name)
    assert spent([tmp_path], NOW).total().tokens == tokens > 0


def test_what_a_split_copied_counts_once(tmp_path):
    path = _busy(tmp_path).close()
    alone = spent([tmp_path], NOW).total()
    shutil.copy(path, tmp_path / "part.kohakutr")
    later = SessionStore(tmp_path / "part.kohakutr")
    later.append_event(
        "ann", "turn_token_usage", {"ts": NOW.timestamp(), "prompt_tokens": 3}
    )
    later.close()
    both = spent([tmp_path], NOW)
    assert both.total().tokens == alone.tokens + 3
    # Only the three new tokens cost something more.
    more = both.total().cost["cost_usd"] - alone.cost["cost_usd"]
    assert more == pytest.approx(3 * 2 / 1_000_000)


def test_a_broken_file_is_told_and_the_others_count(tmp_path, monkeypatch):
    _busy(tmp_path, "good").close()
    bad = _busy(tmp_path, "bad").close()
    # Nothing is known of what a damaged one used, so nothing is said of it.
    (tmp_path / "lost.kohakutr").write_bytes(b"\0" * 9000)
    read = reading.recorded_in

    def one_fails(path, index):
        if path == bad:
            raise OSError("gone")
        return read(path, index)

    monkeypatch.setattr("kohakuterrarium.studio.usage.spent.recorded_in", one_fails)
    found = spent([tmp_path], NOW)
    assert found.unread == 1 and found.total().tokens == 1143


def test_what_a_gems_used_leaves_the_rest_to_be_counted(tmp_path):
    ruby = Written(tmp_path, "ruby")
    ruby.store.meta["started_by"] = {"kind": "gem", "id": "ruby"}
    ruby.add("turn_token_usage", prompt_tokens=7)
    ruby.close()
    other = Written(tmp_path, "other")
    other.add("turn_token_usage", prompt_tokens=100)
    other.close()
    for _ in range(2):
        assert spent([tmp_path], NOW, started_by="ruby").total().tokens_in == 7
        assert spent([tmp_path], NOW).total().tokens_in == 107


def _counted_anew(path):
    store = SessionStore.open_readonly(path)
    try:
        return sorted(recorded(store), key=repr)
    finally:
        store.close(update_status=False)


def test_a_file_is_read_whole_once(tmp_path, monkeypatch):
    path = _busy(tmp_path).close()
    first = recorded_in(path, current_index(tmp_path))
    close_session_index()
    index = current_index(tmp_path)
    one = Written(tmp_path, "busy")

    def goes_on():
        yield "nothing new"
        # What came before is what counts so far, and no longer once this is there.
        one.add("subagent_result", turn=2, name="look", job_id="j", prompt_tokens=90)
        one.add("token_usage", turn=2, prompt_tokens=6, cached_tokens=4)
        yield "a turn that goes on"
        one.add("turn_token_usage", turn=2, prompt_tokens=11, completion_tokens=3)
        one.add("token_usage", turn=2, prompt_tokens=1)
        yield "its total"
        one.add("session_info", model="gpt-6-terra", llm_name="codex/gpt-6-terra")
        one.add("subagent_call", turn=3, job_id="k", model="claude-haiku-5-5")
        one.add("token_usage", turn=3, prompt_tokens=13, carried=True)
        one.add("token_usage", turn=3, prompt_tokens=17, completion_tokens=1)
        yield "another model"
        one.add("subagent_token_usage", turn=3, name="look", job_id="k", tokens_in=19)
        one.add("turn_token_usage", creature="ann:attached:side:2", prompt_tokens=23)
        one.add("turn_token_usage", creature="bob", prompt_tokens=29)
        one.store.meta["agents"] = ["ann", "bob"]
        yield "others beside it"

    # The writer has it open all the time.
    seen = [first.rows]
    for step in goes_on():
        one.store.flush()
        with monkeypatch.context() as closed:
            closed.setattr(SessionStore, "open_readonly", None)
            found = recorded_in(path, index).rows
        assert sorted(found, key=repr) == _counted_anew(path), step
        seen.append(found)
    assert seen[0] == seen[1] and len({len(rows) for rows in seen}) == 3
    # Who asks only that takes nothing away of what is counted.
    one.store.meta["started_by"] = {"id": "ruby"}
    one.close()
    assert starter_in(path, index) == "ruby"
    monkeypatch.setattr(SessionStore, "open_readonly", None)
    assert recorded_in(path, index).started_by == "ruby"


def test_another_file_of_the_same_name_is_read_whole(tmp_path):
    recorded_in(_busy(tmp_path).close(), index := current_index(tmp_path))
    (tmp_path / "elsewhere").mkdir()
    other = Written(tmp_path / "elsewhere", "busy")
    for turn in range(1, 20):
        other.add("turn_token_usage", turn=turn, prompt_tokens=turn)
    path = shutil.copy(other.close(), tmp_path)
    found = recorded_in(tmp_path / "busy.kohakutr", index).rows
    assert sorted(found, key=repr) == _counted_anew(path)
