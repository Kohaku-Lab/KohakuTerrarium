"""What a user has seen of the lessons: who is new, and that nothing opens twice."""

import json

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.lessons.kept import IN_TERMINAL, begin, choose_way, kept
from kohakuterrarium.studio.lessons.lessons import TEXTS, lessons
from kohakuterrarium.studio.manage.point.controls import control_of, controls


def test_somebody_new_stays_new_and_sees_a_lesson_once(tmp_path):
    assert kept(tmp_path).new
    (tmp_path / "first.kohakutr").touch()
    assert kept(tmp_path).new, "their own first session does not end it"
    assert begin("graph", by_itself=True)
    assert not begin("graph", by_itself=True), "another device, or later"
    assert begin("graph"), "who asks sees it again"
    choose_way("gem")
    known = kept(tmp_path)
    assert (known.way, known.seen) == ("gem", ("graph",))


def test_who_has_sessions_sees_nothing_by_itself(tmp_path):
    (tmp_path / "old.kohakutr").touch()
    assert not kept(tmp_path).new
    assert not begin("graph", by_itself=True)
    assert begin("graph")


def test_the_open_session_does_not_count_and_users_are_apart(tmp_path):
    (tmp_path / "open.kohakutr").touch()
    assert kept(tmp_path, but="open.kohakutr").new
    assert not kept(tmp_path, user_id=2).new
    begin("studio")
    assert kept(tmp_path, user_id=2).seen == ()


def test_a_folder_that_takes_nothing_only_keeps_the_lessons_away(tmp_path, monkeypatch):
    (tmp_path / "file").touch()
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "file" / "kt"))
    assert not kept(tmp_path / "sessions").new


def test_what_is_unknown_is_refused():
    with pytest.raises(InvalidRequestError):
        begin("cooking")
    with pytest.raises(InvalidRequestError):
        choose_way("both")


def test_every_step_has_its_control_and_its_words_in_every_language():
    texts = {f.stem: json.loads(f.read_text("utf-8")) for f in TEXTS.glob("*.json")}
    assert len(texts) == 6
    for name, lesson in lessons().items():
        assert name not in IN_TERMINAL
        for step in (*lesson.steps, *(lesson.phone or ())):
            # "graph.port:" is any one of them.
            control = step["control"]
            assert controls().get(control) or control_of(control), step
            for text in filter(None, (step["say"], step.get("way"))):
                said = f"lesson.{name}.{text}"
                assert all(words.get(said) for words in texts.values()), said
    assert len({frozenset(words) for words in texts.values()}) == 1
