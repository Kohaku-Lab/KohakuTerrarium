"""Which values an option of a plugin takes, and what they become."""

import pytest

from kohakuterrarium.modules.plugin.option_validation import (
    PluginOptionError,
    validate_plugin_options,
)

REFUSED = object()
TEXTS = {"type": "list", "item_type": "string", "max_length": 400}


@pytest.mark.parametrize(
    "schema, value, result",
    [
        ({"type": "enum", "values": ["a", "b"]}, "a", "a"),
        ({"type": "enum", "values": ["a", "b"]}, "z", REFUSED),
        ({"type": "enum", "values": ["a", "b"]}, 1, REFUSED),
        ({"type": "string"}, "hello", "hello"),
        ({"type": "string"}, None, None),
        ({"type": "string"}, 1, REFUSED),
        ({"type": "string", "max_length": 10}, "x" * 11, REFUSED),
        ({"type": "int"}, 5, 5),
        ({"type": "int"}, "5", 5),
        ({"type": "int"}, True, REFUSED),
        ({"type": "int"}, "not-num", REFUSED),
        ({"type": "int", "min": 1, "max": 10}, 1, 1),
        ({"type": "int", "min": 1, "max": 10}, 10, 10),
        ({"type": "int", "min": 1, "max": 10}, 0, REFUSED),
        ({"type": "int", "min": 1, "max": 10}, 11, REFUSED),
        ({"type": "float"}, 1.5, 1.5),
        ({"type": "float"}, 5, 5.0),
        ({"type": "float"}, True, REFUSED),
        ({"type": "float"}, "nope", REFUSED),
        ({"type": "float"}, "nan", REFUSED),
        ({"type": "float"}, "-inf", REFUSED),
        *(({"type": "bool"}, v, True) for v in (True, "true", "1", "yes", "y", "on")),
        *(({"type": "bool"}, v, False) for v in (False, "false", "0", "no", "off")),
        ({"type": "bool"}, "maybe", REFUSED),
        ({"type": "bool"}, 1.5, REFUSED),
        ({"type": "list"}, (1, 2), [1, 2]),
        ({"type": "list"}, "no", REFUSED),
        ({"type": "list", "max_items": 2}, [1, 2, 3], REFUSED),
        ({"type": "list", "item_type": "int"}, ["1", "2"], [1, 2]),
        (TEXTS, ["a" * 400], ["a" * 400]),
        (TEXTS, ["a" * 401], REFUSED),
        ({"type": "dict"}, {"a": 1}, {"a": 1}),
        ({"type": "dict"}, [1, 2], REFUSED),
        ({"type": "weird"}, "x", REFUSED),
    ],
)
def test_a_value_is_made_to_fit_its_type_or_refused(schema, value, result):
    if result is REFUSED:
        with pytest.raises(PluginOptionError):
            validate_plugin_options("p", {"k": value}, {"k": schema})
    else:
        found = validate_plugin_options("p", {"k": value}, {"k": schema})["k"]
        assert found == result and type(found) is type(result)


@pytest.mark.parametrize(
    "values, schema, says",
    [
        ("not a dict", {}, "object"),
        ({"k": 1}, {}, "declares no options"),
        ({"unknown": 1}, {"known": {"type": "int"}}, "known"),
    ],
)
def test_options_nobody_declared_are_refused(values, schema, says):
    with pytest.raises(PluginOptionError, match=says):
        validate_plugin_options("p", values, schema)
    assert validate_plugin_options("p", {}, schema) == {}
