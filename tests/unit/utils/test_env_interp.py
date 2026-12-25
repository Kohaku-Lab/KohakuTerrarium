"""``${NAME}`` and ``${NAME:default}`` in the values of a config."""

import pytest

from kohakuterrarium.utils.env_interp import interpolate_env_vars, unset_env_vars


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("KT_X", "x")
    monkeypatch.setenv("KT_EMPTY", "")
    monkeypatch.delenv("KT_GONE", raising=False)
    monkeypatch.delenv("KT_ALSO_GONE", raising=False)


@pytest.mark.parametrize(
    "value, filled, unset",
    [
        ("no markers here", "no markers here", []),
        ("https://${KT_X}/${KT_X}", "https://x/x", []),
        ("a${KT_GONE}b", "ab", ["KT_GONE"]),
        ("${KT_GONE:fallback}${KT_GONE:}", "fallback", []),
        ("${KT_X:fallback}${KT_EMPTY}", "x", []),
        (
            {"a": "${KT_GONE}", "b": ["${KT_X}", {"c": "${KT_ALSO_GONE}${KT_GONE}"}]},
            {"a": "", "b": ["x", {"c": ""}]},
            ["KT_GONE", "KT_ALSO_GONE"],
        ),
        ([7, None, True], [7, None, True], []),
    ],
)
def test_a_value_with_names_in_it(value, filled, unset):
    assert interpolate_env_vars(value) == filled
    assert unset_env_vars(value) == unset


def test_a_changed_variable_is_seen(monkeypatch):
    assert interpolate_env_vars("${KT_X}") == "x"
    monkeypatch.setenv("KT_X", "second")
    assert interpolate_env_vars("${KT_X}") == "second"
