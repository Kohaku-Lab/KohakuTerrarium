"""``studio/identity/session_summary.py``: a file by hand, and the variable before it."""

import pytest

from kohakuterrarium.studio.identity import session_summary as ss


@pytest.fixture(autouse=True)
def _no_variable(monkeypatch):
    monkeypatch.delenv(ss.SOURCE_ENV, raising=False)


@pytest.mark.parametrize("text", ["{nope", '{"source": "magic"}'])
def test_a_file_that_makes_no_sense_reads_as_defaults(text):
    ss.settings_path().write_text(text, encoding="utf-8")
    assert ss.load_settings() == ss.SummarySettings("llm", 5, "")


def test_a_save_keeps_the_rest_and_the_variable_only_changes_the_source(monkeypatch):
    ss.save_settings({"source": "compaction"})
    ss.save_settings({"every_n_turns": 2})
    monkeypatch.setenv(ss.SOURCE_ENV, "off")
    assert ss.load_settings() == ss.SummarySettings("off", 2, "")
    assert ss.load_settings(apply_env=False).source == "compaction"
    monkeypatch.setenv(ss.SOURCE_ENV, "bogus")
    assert ss.load_settings().source == "compaction"
