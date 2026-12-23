"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.palette.rank`."""

from kohakuterrarium.builtins.ktui.palette.entry import COMMAND, Entry
from kohakuterrarium.builtins.ktui.palette.rank import found

ENTRIES = [
    Entry("Allow tool: bash?", "python -m pytest", "needs you · coder"),
    Entry("reviewer", "idle · openai/gpt-6-luna", "creature"),
    Entry("#review", "ready to look at", "channel"),
    Entry("/model", "switch the model", COMMAND),
    Entry("/retry", "repeat the last turn", COMMAND),
    Entry("/theme", "colour theme (remembered)", COMMAND),
    Entry("/older", "load the older turns", COMMAND),
    Entry("gpt-6-luna", "openai", "model for coder"),
    Entry("repeat_guard", "on · stops a call that keeps failing", "plugin"),
    Entry("API keys", "keys and sign-ins", "settings", words="secret"),
]


def _names(query: str) -> list[str]:
    return [e.name for e in found(ENTRIES, query)]


def test_nothing_typed_keeps_the_order_given():
    assert found(ENTRIES, "") == found(ENTRIES, "  ") == ENTRIES


def test_a_name_beats_what_is_said_about_another():
    assert _names("luna") == ["gpt-6-luna", "reviewer"]
    assert _names("repe") == ["repeat_guard", "/retry"]


def test_a_name_starting_with_it_comes_first_then_a_part_then_the_middle():
    names = ["overview", "code-view", "view", "viewer"]
    ranked = found([Entry(n) for n in names], "view")
    assert [e.name for e in ranked] == ["view", "viewer", "code-view", "overview"]


def test_every_word_has_to_be_there_in_any_order():
    assert _names("guard repeat") == ["repeat_guard"]
    assert _names("keys api") == ["API keys"]
    assert _names("review luna") == ["reviewer"]
    assert _names("review nothing") == []


def test_marks_case_and_hidden_words():
    assert _names("REVIEW") == ["#review", "reviewer"], "the whole name first"
    assert _names("#re") == ["#review"]
    assert _names("revie") == ["reviewer", "#review"], "equals keep their order"
    assert _names("secret") == ["API keys"]


def test_a_slash_lists_commands_only():
    assert _names("/") == ["/model", "/retry", "/theme", "/older"]
    assert _names("/the") == ["/theme", "/model", "/retry", "/older"]
    assert _names("/repe") == ["/retry"], "not the plugin"


def test_what_follows_a_command_is_its_own():
    assert _names("/model ") == _names("/model luna 6") == ["/model"]
    assert _names("/mod luna") == [], "a part of a name is no command to run"
