"""Unit tests for :mod:`kohakuterrarium.core.tools.native_validation`."""

import pytest

from kohakuterrarium.core.tools.native_validation import (
    NativeToolOptionError,
    validate_native_tool_options,
)

ENUM = {"type": "enum", "values": ["a", "b"]}
BOUNDED = {"min": 1, "max": 10}


@pytest.mark.parametrize(
    "spec,value,read",
    [
        (ENUM, "a", "a"),
        ({"type": "string"}, "x" * 128, "x" * 128),
        ({"type": "int"}, "5", 5),
        ({"type": "int", **BOUNDED}, 10, 10),
        ({"type": "float"}, 5, 5.0),
        ({"type": "float", **BOUNDED}, "1", 1.0),
        ({"type": "bool"}, True, True),
        ({"type": "bool"}, "Yes", True),
        ({"type": "bool"}, "off", False),
    ],
)
def test_a_value_is_read_as_its_type(spec, value, read):
    [got] = validate_native_tool_options("t", {"k": value}, {"k": spec}).values()
    assert (type(got), got) == (type(read), read)


@pytest.mark.parametrize("value", [None, ""])
def test_an_empty_value_is_left_out(value):
    assert validate_native_tool_options("t", {"k": value}, {"k": ENUM}) == {}


@pytest.mark.parametrize(
    "spec,value",
    [
        (ENUM, "c"),
        (ENUM, 1),
        ({"type": "string"}, 1),
        ({"type": "string"}, "x" * 129),
        ({"type": "string", "max_length": 3}, "four"),
        ({"type": "int"}, True),
        ({"type": "int"}, "many"),
        ({"type": "int", **BOUNDED}, 0),
        ({"type": "int", **BOUNDED}, 11),
        ({"type": "float"}, False),
        ({"type": "float"}, "many"),
        ({"type": "float", **BOUNDED}, 0.9),
        ({"type": "float", **BOUNDED}, 10.1),
        ({"type": "bool"}, "maybe"),
        ({"type": "bool"}, 1),
        ({"type": "weird"}, "x"),
    ],
)
def test_a_wrong_value_is_refused(spec, value):
    with pytest.raises(NativeToolOptionError):
        validate_native_tool_options("t", {"k": value}, {"k": spec})


@pytest.mark.parametrize("values", [["k"], {"unknown": 1}])
def test_wrong_options_are_refused(values):
    with pytest.raises(NativeToolOptionError):
        validate_native_tool_options("t", values, {"k": ENUM})


@pytest.mark.parametrize(
    "tool,size,allowed",
    [
        ("image_gen", "auto", True),
        ("image_gen", "64x4096", True),
        ("image_gen", "wide", False),
        ("image_gen", "63x1024", False),
        ("image_gen", "4097x1024", False),
        ("image_gen", "1024x63", False),
        ("image_gen", "1024x4097", False),
        ("other", "wide", True),
    ],
)
def test_the_size_of_an_image_has_bounds(tool, size, allowed):
    schema = {"size": {"type": "string"}}
    if allowed:
        assert validate_native_tool_options(tool, {"size": size}, schema) == {
            "size": size
        }
    else:
        with pytest.raises(NativeToolOptionError):
            validate_native_tool_options(tool, {"size": size}, schema)
