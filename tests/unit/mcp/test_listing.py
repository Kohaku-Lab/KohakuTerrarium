"""``mcp/listing.py``: bounded lines, pages and the search over MCP tools."""

import pytest

from kohakuterrarium.mcp.listing import (
    MAX_SERVER_INSTRUCTIONS_CHARS,
    first_nonempty_line,
    one_line,
    parse_page,
    search_tools,
    server_instructions,
)

_FILES = {
    "name": "files",
    "status": "connected",
    "tools": [
        {"name": "read_file", "description": "Open a text file"},
        {"name": "read", "description": "Read one file"},
        {"name": "reader", "description": "Read many files"},
    ],
}
_MATH = {
    "name": "math",
    "status": "connected",
    "tools": [
        {"name": "add", "description": "Sum two numbers " + "x" * 1000 + " needle"},
        {"name": "read_total", "description": "Café STRASSE"},
    ],
}
_BROKEN = {
    "name": "broken",
    "status": "error",
    "tools": [{"name": "read_broken", "description": "Read despite error"}],
}


def test_text_becomes_one_bounded_line():
    assert one_line(None) == ""
    assert one_line("  a\n\tb   c  ") == "a b c"
    long = one_line("word " * 200, 50)
    assert len(long) <= 50 and long.endswith("...")
    assert first_nonempty_line(" \n\t") == ""
    assert first_nonempty_line("\n  first   line \nsecond") == "first line"
    assert first_nonempty_line("# Files\n\nReads files.") == "Reads files."
    assert first_nonempty_line("x" * 500, 120) == "x" * 117 + "..."


def test_server_instructions_capped_with_marker():
    text = "a" * MAX_SERVER_INSTRUCTIONS_CHARS
    assert server_instructions(f"  {text}  ") == text
    assert server_instructions(text + "b" * 12) == (
        f"{text}\n[... 12 more characters of server instructions truncated]"
    )


@pytest.mark.parametrize(
    ("asked", "page"),
    [
        ({}, (0, 50)),
        ({"offset": -5, "limit": 999}, (0, 200)),
        ({"offset": "20", "limit": "3"}, (20, 3)),
        ({"offset": "bad", "limit": 0}, (0, 1)),
    ],
)
def test_a_page_stays_within_its_bounds(asked, page):
    assert parse_page(asked) == page


@pytest.mark.parametrize(
    ("query", "server", "found"),
    [
        ("read", None, ["read", "read_file", "reader", "read_total"]),
        ("read file", None, ["read", "read_file", "reader"]),
        ("math read", None, ["read_total"]),
        ("sum numbers", None, ["add"]),
        ("needle", None, ["add"]),
        ("CAFÉ straße", None, ["read_total"]),
        ("missing", None, []),
        (
            "how do I sum up the numbers in files?",
            None,
            ["add", "read_file", "read", "reader"],
        ),
        ("read", "math", ["read_total"]),
        ("broken", None, []),
        ("   ", None, []),
    ],
    ids=[
        "exact name first",
        "all words",
        "server name",
        "description",
        "long description",
        "unicode case",
        "a word nobody has",
        "a sentence, by the most of its words",
        "one server",
        "server that failed",
        "blank",
    ],
)
def test_search_finds_and_ranks(query, server, found):
    hits = search_tools([_FILES, _MATH, _BROKEN], query, server=server)
    assert [hit.tool["name"] for hit in hits] == found
