"""Unit tests for :mod:`kohakuterrarium.mcp.listing`."""

from kohakuterrarium.mcp.listing import (
    MAX_LINE_CHARS,
    MAX_SERVER_INSTRUCTIONS_CHARS,
    clamp_line,
    first_nonempty_line,
    one_line,
    parse_page,
    search_tools,
    server_instructions,
)


class TestTextBounds:
    def test_clamp_line_caps_length_with_ellipsis(self):
        assert clamp_line("short") == "short"
        capped = clamp_line("a" * (MAX_LINE_CHARS + 20))
        assert len(capped) == MAX_LINE_CHARS
        assert capped.endswith("...")
        assert clamp_line("abcdef", 3) == "abc"

    def test_one_line_collapses_whitespace_and_handles_none(self):
        assert one_line(None) == ""
        assert one_line("  a\n\tb   c  ") == "a b c"
        long = one_line("word " * 200, 50)
        assert len(long) <= 50
        assert long.endswith("...")

    def test_first_nonempty_line_skips_blanks_and_clamps(self):
        assert first_nonempty_line("") == ""
        assert first_nonempty_line(" \n\t") == ""
        assert first_nonempty_line("# Files\n\nReads files.") == "Reads files."
        assert first_nonempty_line("# Files\n---") == "Files"
        assert first_nonempty_line("\n  first   line \nsecond") == "first line"
        long = first_nonempty_line("x" * 500, 120)
        assert len(long) == 120
        assert long.endswith("...")

    def test_server_instructions_capped_with_marker(self):
        text = "a" * (MAX_SERVER_INSTRUCTIONS_CHARS + 12)
        capped = server_instructions(text)
        assert (
            "a" * MAX_SERVER_INSTRUCTIONS_CHARS
            + "\n[... 12 more characters of server instructions truncated]"
            in capped
        )
        assert server_instructions("  hello  ") == "hello"


class TestParsePage:
    def test_defaults_and_clamps(self):
        assert parse_page({}) == (0, 50)
        assert parse_page({"offset": 10, "limit": 50}) == (10, 50)
        assert parse_page({"offset": -5, "limit": 999}) == (0, 200)
        assert parse_page({"offset": "20", "limit": "3"}) == (20, 3)
        assert parse_page({"offset": "bad", "limit": 0}) == (0, 1)


class TestSearchTools:
    def _servers(self):
        return [
            {
                "name": "files",
                "status": "connected",
                "tools": [
                    {"name": "read_file", "description": "Open a text file"},
                    {"name": "read", "description": "Read one file"},
                    {"name": "reader", "description": "Read many files"},
                ],
            },
            {
                "name": "math",
                "status": "connected",
                "tools": [
                    {"name": "add", "description": "Sum two numbers"},
                    {"name": "read_total", "description": "Read the running total"},
                ],
            },
            {
                "name": "broken",
                "status": "error",
                "tools": [{"name": "read_broken", "description": "Read despite error"}],
            },
        ]

    def test_multiword_and_substring_across_server_name_tool_and_description(self):
        hits = search_tools(self._servers(), "read file")
        assert [h.tool["name"] for h in hits] == [
            "read",
            "read_file",
            "reader",
        ]
        hits = search_tools(self._servers(), "math read")
        assert [h.tool["name"] for h in hits] == ["read_total"]
        hits = search_tools(self._servers(), "sum numbers")
        assert [h.tool["name"] for h in hits] == ["add"]

    def test_unicode_casefold(self):
        servers = [
            {
                "name": "unicode",
                "status": "connected",
                "tools": [
                    {"name": "scan", "description": "Café STRASSE read"},
                ],
            }
        ]
        assert len(search_tools(servers, "CAFÉ straße")) == 1
        assert len(search_tools(servers, "café read straße")) == 1
        assert search_tools(servers, "missing") == []

    def test_a_sentence_finds_the_tools_with_the_most_of_its_words(self):
        hits = search_tools(self._servers(), "how do I sum up the numbers in files?")
        assert [h.tool["name"] for h in hits][:2] == ["add", "read_file"]

    def test_exact_name_ranks_first_and_ties_keep_manager_order(self):
        hits = search_tools(self._servers(), "read")
        assert [h.tool["name"] for h in hits] == [
            "read",
            "read_file",
            "reader",
            "read_total",
        ]
        assert [h.tool["name"] for h in hits[:2]] == ["read", "read_file"]
        names = [h.server for h in hits]
        assert names.index("files") < names.index("math")

    def test_server_scope_and_unavailable_servers(self):
        hits = search_tools(self._servers(), "read", server="math")
        assert [(h.server, h.tool["name"]) for h in hits] == [("math", "read_total")]
        assert search_tools(self._servers(), "broken") == []
        assert search_tools(self._servers(), "   ") == []

    def test_matches_full_description_beyond_summary_window(self):
        servers = [
            {
                "name": "s",
                "status": "connected",
                "tools": [
                    {
                        "name": "t",
                        "description": "x" * 1000 + " needle " + "y" * 1000,
                    }
                ],
            }
        ]
        hits = search_tools(servers, "needle")
        assert [h.tool["name"] for h in hits] == ["t"]
