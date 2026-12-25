"""Which command a name runs when several sources have one of that name."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.user_command.aggregate import (
    CommandContribution,
    CommandProvenance,
    UserCommandCollisionError,
    aggregate_user_commands,
)


def _from(source, name, *aliases, override=False):
    kind, _, origin = source.partition(":")
    return CommandContribution(
        name=name,
        command=SimpleNamespace(aliases=list(aliases)),
        provenance=CommandProvenance(source=kind, origin=origin),
        override=override,
    )


@pytest.mark.parametrize(
    "given, winners",
    [
        ([], {}),
        (
            [_from("plugin:acme", "goal", "g"), _from("builtin", "clear", "c")],
            {"goal": 0, "clear": 1},
        ),
        # the one that says so replaces the other, whatever its source
        (
            [_from("builtin", "goal"), _from("plugin:acme", "goal", override=True)],
            {"goal": 1},
        ),
        (
            [_from("constructor", "model", override=True), _from("builtin", "model")],
            {"model": 0},
        ),
        # an alias equal to the own name counts for nothing
        ([_from("builtin", "thing", "thing", "t")], {"thing": 0}),
        # the aliases of a replaced command go with it
        (
            [
                _from("builtin", "goal", override=True),
                _from("plugin:acme", "goal", "help"),
                _from("builtin", "help"),
            ],
            {"goal": 0, "help": 2},
        ),
    ],
)
def test_one_command_wins_each_name(given, winners):
    commands, provenance = aggregate_user_commands(given)
    assert commands == {name: given[i].command for name, i in winners.items()}
    assert provenance == {name: given[i].provenance for name, i in winners.items()}


@pytest.mark.parametrize(
    "given, named",
    [
        ([_from("builtin", "goal"), _from("plugin:acme", "goal")], "goal"),
        ([_from("package:other", "goal"), _from("plugin:acme", "goal")], "goal"),
        (
            [
                _from("plugin:one", "goal", override=True),
                _from("plugin:acme", "goal", override=True),
            ],
            "goal",
        ),
        ([_from("builtin", "model"), _from("plugin:acme", "goal", "model")], "model"),
        ([_from("builtin", "a", "x"), _from("plugin:acme", "b", "x")], "/x"),
    ],
)
def test_two_that_want_one_name_are_an_error_that_names_them(given, named):
    with pytest.raises(UserCommandCollisionError) as error:
        aggregate_user_commands(given)
    assert named in str(error.value) and "plugin:acme" in str(error.value)
