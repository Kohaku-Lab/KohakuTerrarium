"""``browser.snapshot``: what a page snapshot looks like after parsing, cleaning, filters."""

from pathlib import Path

import pytest

from kohakuterrarium.browser.page import snapshot as snap
from kohakuterrarium.errors import NotFoundError

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "browser" / "snapshots"
NAMES = ("controls", "controls_after", "edge", "frames", "hidden")


def recorded(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8").rstrip("\n")


def cleaned(name: str) -> list[snap.Node]:
    return snap.clean(snap.parse(recorded(name)))


def text_of(nodes, **filters) -> str:
    return snap.render(nodes, **filters).text


class TestParse:
    @pytest.mark.parametrize("name", NAMES)
    def test_recorded_snapshots_round_trip_and_shrink_when_cleaned(self, name):
        raw = recorded(name)
        assert snap.to_text(snap.parse(raw)) == raw
        assert len(snap.to_text(cleaned(name))) < len(raw)

    def test_the_fields_of_recorded_lines(self):
        refs = snap.index_refs(snap.parse(recorded("controls")))
        assert [(c.kind, c.role, c.value) for c in refs["e17"].children] == [
            ("prop", "/placeholder", "Your name"),
            ("text", "text", "Ada"),
        ]
        assert refs["e14"].value == "Update your details below. Status: idle"
        assert (refs["e53"].name, refs["e53"].value) == ('Quote "this": yes', "Q")
        frames = snap.index_refs(snap.parse(recorded("frames")))
        assert frames["f1e2"].name == frames["f2e2"].name == "Frame button"
        (box,) = snap.parse('- checkbox "News" [checked] [ref=e9] [cursor=pointer]')
        assert (box.role, box.name, box.ref) == ("checkbox", "News", "e9")
        assert box.has_attr("checked") and box.attr("cursor") == "pointer"

    @pytest.mark.parametrize(
        "line,name,value,shown",
        [
            (
                r'- paragraph: "tab\there \"q\" \x41 é back\\slash"',
                None,
                'tab\there "q" A é back\\slash',
                '- paragraph: tab\there "q" A é back\\slash',
            ),
            (
                r'- paragraph: "a: \"b\"\nc"',
                None,
                'a: "b"\nc',
                r'- paragraph: "a: \"b\"\nc"',
            ),
            (
                "- 'button \"It''s: here\" [ref=e1]': v",
                "It's: here",
                "v",
                "- 'button \"It''s: here\" [ref=e1]': v",
            ),
        ],
        ids=["escapes", "quoted_again", "doubled_single_quote"],
    )
    def test_quoted_text(self, line, name, value, shown):
        (node,) = snap.parse(line)
        assert (node.name, node.value) == (name, value)
        assert snap.to_text([node]) == shown

    @pytest.mark.parametrize(
        "value,shown",
        [
            ("plain", "plain"),
            ("", '""'),
            (" lead", '" lead"'),
            ("on", '"on"'),
            ("3.5", '"3.5"'),
            ("a{b}", '"a{b}"'),
            ("a\x01b", '"a\\x01b"'),
        ],
        ids=["plain", "empty", "space", "word", "number", "brace", "control"],
    )
    def test_a_value_is_quoted_when_yaml_would_misread_it(self, value, shown):
        node = snap.Node(kind="text", role="text", value=value)
        assert snap.to_text([node]) == f"- text: {shown}"

    @pytest.mark.parametrize(
        "line",
        [
            '- button "unterminated name',
            "- ???weird [ref=e5",
            "- 'unterminated quoted key",
            "- 'button \"A: b\" junk': v",
            '- paragraph: "unterminated value',
            "plain text without a dash",
            "- ",
            '- button "ok" trailing-garbage',
            '- button "ok" [ref=e1] junk:',
        ],
    )
    def test_a_line_of_unknown_shape_is_kept_as_it_is(self, line):
        text = f'- main [ref=e1]:\n  {line}\n  - button "After" [ref=e2]'
        nodes = snap.parse(text)
        assert snap.to_text(nodes) == text
        assert nodes[0].children[0].kind == "opaque"
        assert snap.index_refs(nodes)["e2"].name == "After"

    @pytest.mark.parametrize(
        "text,shown",
        [
            (
                '- ~~mystery~~:\n  - button "In" [ref=e4]',
                '- ~~mystery~~:\n  - button "In" [ref=e4]',
            ),
            (
                '- main:\n\n     - button "Deep"\n- link "Top"',
                '- main:\n  - button "Deep"\n- link "Top"',
            ),
            (
                '- main:\r\n  - button "X" [ref=e1]\r\n',
                '- main:\n  - button "X" [ref=e1]',
            ),
        ],
        ids=["children_of_an_unknown_line", "blank_lines_and_odd_indent", "crlf"],
    )
    def test_the_tree_is_read_from_the_indentation(self, text, shown):
        assert snap.to_text(snap.parse(text)) == shown

    def test_nesting_beyond_max_depth_is_flattened_not_fatal(self):
        deep = "\n".join("  " * i + f"- group [ref=e{i}]:" for i in range(500))
        nodes = snap.parse(deep + "\n" + "  " * 500 + '- button "Bottom" [ref=e999]')
        assert max(depth for _, depth, _ in snap.walk(nodes)) < snap.MAX_DEPTH
        refs = snap.index_refs(nodes)
        assert refs["e999"].name == "Bottom" and len(refs) == 501
        assert "Bottom" in snap.render(snap.clean(nodes)).text


CONTAINERS = (
    "banner complementary contentinfo form group list main menu navigation region "
    "toolbar"
).split()
SCOPES = "alertdialog article dialog grid iframe row table treegrid".split()


class TestCleaning:
    def test_a_box_that_is_not_ticked_says_so(self):
        nodes = snap.clean(
            snap.parse(
                '- checkbox "News" [checked] [ref=e1] [cursor=pointer]\n'
                '- checkbox "Keep the price" [ref=e2] [cursor=pointer]\n'
                '- checkbox "All rows" [checked=mixed] [ref=e3]\n'
                '- radio "Free" [ref=e4]:\n  - text: 0 EUR\n'
                '- switch "Dark" [disabled] [ref=e5]\n'
                '- menuitemcheckbox "Ruler" [ref=e6]\n'
                '- button "Save" [ref=e7]'
            )
        )
        text = snap.to_text(nodes)
        assert text.splitlines() == [
            '- checkbox "News" [checked] [ref=e1]',
            '- checkbox "Keep the price" [not checked] [ref=e2]',
            '- checkbox "All rows" [checked=mixed] [ref=e3]',
            '- radio "Free" [not checked] [ref=e4]:',
            "  - text: 0 EUR",
            '- switch "Dark" [disabled] [not checked] [ref=e5]',
            '- menuitemcheckbox "Ruler" [not checked] [ref=e6]',
            '- button "Save" [ref=e7]',
        ]
        assert snap.to_text(snap.parse(text)) == text

    def test_the_title_of_a_folded_group_can_be_clicked(self):
        nodes = snap.clean(
            snap.parse(
                "- main [ref=e1]:\n"
                "  - group [ref=e2]:\n"
                '    - generic "Filters" [ref=e3]\n'
                "  - group [ref=e4]:\n"
                '    - generic "Dates" [ref=e5]\n'
                "    - generic [ref=e6]:\n"
                "      - text: From\n"
                '      - textbox "Day" [ref=e7]\n'
                '  - generic "A plain name" [ref=e8]: words'
            )
        )
        refs = snap.index_refs(nodes)
        assert {"e3", "e5", "e7"} <= set(refs)
        assert "e8" not in refs
        assert '- generic "Filters" [ref=e3]' in text_of(nodes, interactive=True)

    def test_only_what_can_be_acted_on_or_scoped_to_keeps_its_ref(self):
        raw = snap.parse(recorded("controls"))
        kept = set(snap.index_refs(snap.prune_refs(raw)))
        assert {
            f"e{n}" for n in (3, 15, 17, 21, 22, 25, 28, 29, 31, 33, 42, 52)
        } <= kept
        dropped = (1, 2, 4, 5, 9, 13, 14, 16, 32, 34, 39, 41, 48, 49)
        assert kept.isdisjoint(f"e{n}" for n in dropped)

    @pytest.mark.parametrize(
        "line,keeps",
        [
            *[(role, False) for role in CONTAINERS],
            *[(f'{role} "Cart"', True) for role in CONTAINERS],
            *[(role, True) for role in SCOPES],
            ('widgetx "W" [expanded]', True),
            ('img "Logo"', False),
        ],
    )
    def test_which_line_keeps_its_ref(self, line, keeps):
        (node,) = snap.prune_refs(snap.parse(f"- {line} [ref=e1]:\n  - text: x"))
        assert (node.ref, node.uid) == ("e1" if keeps else None, "e1")

    @pytest.mark.parametrize(
        "step,before,after",
        [
            (
                snap.drop_aria_hidden,
                '- main:\n  - generic [aria-hidden] [ref=e3]:\n    - button "In"\n'
                '  - button "Kept" [ref=e5]',
                '- main:\n  - button "Kept" [ref=e5]',
            ),
            (
                snap.strip_noise,
                '- generic [active] [ref=e1]:\n  - link "A" [ref=e2] [cursor=pointer]\n'
                '  - textbox "B" [active] [ref=e3]\n'
                "  - generic [ref=e4] [box=1,2,3,4]: x",
                '- generic [ref=e1]:\n  - link "A" [ref=e2]\n'
                '  - textbox "B" [active] [ref=e3]\n'
                "  - generic [ref=e4] [box=1,2,3,4]: x",
            ),
            (
                snap.drop_label_echo,
                '- generic:\n  - text: Name\n  - textbox "Name"\n  - text: Other',
                '- generic:\n  - textbox "Name"\n  - text: Other',
            ),
            (
                snap.drop_label_echo,
                "- generic:\n  - text: Save\n  - paragraph: Save",
                "- generic:\n  - text: Save\n  - paragraph: Save",
            ),
        ],
        ids=["aria_hidden", "noise", "label_echo", "no_control_no_echo"],
    )
    def test_what_a_step_takes_away(self, step, before, after):
        nodes = snap.parse(before)
        assert snap.to_text(step(nodes)) == after
        assert snap.to_text(nodes) == before, "the input was changed"

    @pytest.mark.parametrize(
        "before,after",
        [
            (
                "- generic:\n"
                '  - generic:\n    - button "One"\n'
                '  - generic:\n    - button "Two"\n    - button "Three"\n'
                '  - generic "Named":\n    - button "Four"\n'
                '  - generic [ref=e6]:\n    - button "Five"',
                '- button "One"\n'
                '- generic:\n  - button "Two"\n  - button "Three"\n'
                '- generic "Named":\n  - button "Four"\n'
                '- generic [ref=e6]:\n  - button "Five"',
            ),
            (
                "- generic: hello\n- generic:\n  - text: a",
                "- generic: hello\n- text: a",
            ),
            (
                '- table:\n  - rowgroup:\n    - row [ref=e2]:\n      - cell "A"',
                '- table:\n  - row [ref=e2]:\n    - cell "A"',
            ),
            (
                '- list:\n  - listitem:\n    - link "Home":\n      - /url: /home\n'
                "  - listitem:\n    - strong: Note",
                '- list:\n  - link "Home":\n    - /url: /home\n  - strong: Note',
            ),
            ('- paragraph:\n  - link "More" [ref=e4]', '- link "More" [ref=e4]'),
        ],
        ids=["generic", "generic_with_text", "rowgroup", "listitem", "paragraph"],
    )
    def test_a_wrapper_around_one_thing_folds(self, before, after):
        assert snap.to_text(snap.collapse_wrappers(snap.parse(before))) == after

    @pytest.mark.parametrize(
        "text",
        [
            "- listitem:\n  - article [ref=e4]:\n    - text: Umbrella $12\n"
            '    - button "Add"',
            '- listitem:\n  - link "A"\n  - link "B"',
            "- listitem: just text",
            '- listitem "Named":\n  - link "C"',
            '- listitem [ref=e9]:\n  - link "D"',
            '- banner:\n  - link "Logo"',
            "- rowgroup:\n  - row: one\n  - row: two",
        ],
        ids=["group", "two", "text", "named", "ref", "landmark", "rows"],
    )
    def test_a_wrapper_that_says_something_stays(self, text):
        nested = "- list:\n" + "\n".join(f"  {line}" for line in text.split("\n"))
        assert snap.to_text(snap.collapse_wrappers(snap.parse(nested))) == nested

    def test_a_recorded_page_after_all_steps(self):
        text = snap.to_text(cleaned("controls"))
        assert text.startswith('- banner:\n  - navigation "Primary" [ref=e3]:\n')
        for shown in (
            '    - list:\n      - link "Home" [ref=e6]:',
            '- textbox "Name" [ref=e17]:',
            "- generic [ref=e52]: Clickable card",
            '- heading "Account settings" [level=1]',
            '- radio "Free" [checked] [ref=e25]',
            "- text: Second item with",
        ):
            assert shown in text
        for gone in ("[cursor=", "[active]", "e13]", "- text: Name", "- text: Subscr"):
            assert gone not in text
        assert text.count("- rowgroup:") == 1


class TestFilters:
    @pytest.mark.parametrize(
        "page,filters,expected",
        [
            ("controls", {"depth": 1}, ["- banner", "- main"]),
            (
                "controls",
                {"query": "alice"},
                [
                    "- main:",
                    "  - table [ref=e31]:",
                    "    - rowgroup:",
                    "      - row [ref=e38]:",
                    '        - cell "Alice"',
                ],
            ),
            ("controls", {"query": "zzz-no-such-text"}, []),
            (
                "frames",
                {"interactive": True},
                [
                    "- iframe [ref=e3]:",
                    '  - button "Frame button" [ref=f1e2]',
                    '  - textbox "Frame input" [ref=f1e3]: inside',
                    "- iframe [ref=e4]:",
                    '  - button "Frame button" [ref=f2e2]',
                    '  - textbox "Frame input" [ref=f2e3]: inside',
                    '- button "Shadow button" [ref=e6]',
                    '- textbox "Shadow input" [ref=e7]',
                ],
            ),
            (
                "controls",
                {"ref": "e31", "query": "remove", "interactive": True},
                [
                    "- row [ref=e38]:",
                    "  - text: Alice Admin",
                    '  - button "Remove" [ref=e42]',
                    "- row [ref=e43]:",
                    "  - text: Bob Viewer",
                    '  - button "Remove" [ref=e47]',
                ],
            ),
            ("controls", {"ref": "e15", "depth": 1}, ['- form "Profile" [ref=e15]']),
        ],
        ids=["depth", "query", "no_match", "interactive", "three", "ref_and_depth"],
    )
    def test_the_whole_view_of_a_recorded_page(self, page, filters, expected):
        assert text_of(cleaned(page), **filters).splitlines() == expected

    def test_the_head_of_a_part_of_a_page(self):
        table = text_of(cleaned("controls"), ref="e31")
        assert table.splitlines()[0] == "- table [ref=e31]:"
        assert "Alice" in table and "Account settings" not in table
        form = text_of(cleaned("controls"), ref="e15", depth=2)
        assert form.splitlines()[:3] == [
            '- form "Profile" [ref=e15]:',
            '  - textbox "Name" [ref=e17]:',
            "    - /placeholder: Your name",
        ]
        link = snap.parse('- link "A" [ref=e1]:\n  - /url: /a\n  - img "x"')
        assert text_of(link, depth=1) == '- link "A" [ref=e1]:\n  - /url: /a'

    @pytest.mark.parametrize("ref", ["e999", "e14"], ids=["never_there", "pruned"])
    def test_a_ref_that_is_not_shown_is_unknown(self, ref):
        with pytest.raises(snap.UnknownRefError, match=ref) as info:
            snap.render(cleaned("controls"), ref=ref)
        assert isinstance(info.value, NotFoundError)

    def test_a_depth_below_one_is_refused(self):
        with pytest.raises(ValueError):
            snap.render(cleaned("controls"), depth=0)

    def test_a_query_finds_addresses_and_values_too(self):
        assert "/docs?page=1&q=a" in text_of(cleaned("controls"), query="PAGE=1")
        out = text_of(cleaned("controls"), query="ada")
        assert '- textbox "Name" [ref=e17]:' in out and "- text: Ada" in out

    def test_the_interactive_view_keeps_controls_with_named_context(self):
        out = text_of(cleaned("controls"), interactive=True)
        lines = out.splitlines()
        for line in (
            '- navigation "Primary" [ref=e3]:',
            '  - link "Home" [ref=e6]:',
            '- form "Profile" [ref=e15]:',
            '  - checkbox "Subscribe to news" [checked] [ref=e21]',
            "- generic [ref=e52]: Clickable card",
            "- row [ref=e38]:",
            "  - text: Alice Admin",
            '  - button "Remove" [ref=e42]',
        ):
            assert line in lines
        assert "- listitem:\n  - text: Second item with\n  - link" in out
        for absent in ("- heading", "paragraph", "- list ", "First item"):
            assert absent not in out

    @pytest.mark.parametrize(
        "raw,expected",
        [
            (
                "- generic [ref=e4] [cursor=pointer]:\n"
                "  - paragraph [ref=e5]: Card title\n"
                '  - button "b" [ref=e6]',
                [
                    "- generic [ref=e4]:",
                    "  - text: Card title",
                    '  - button "b" [ref=e6]',
                ],
            ),
            (
                '- list:\n  - listitem [ref=e2]:\n    - link "Home" [ref=e3]\n'
                "  - listitem [ref=e4]:\n    - generic [ref=e5]:\n"
                '      - text: Umbrella $12\n      - button "Add" [ref=e6]',
                [
                    '- link "Home" [ref=e3]',
                    "- listitem:",
                    "  - text: Umbrella $12",
                    '  - button "Add" [ref=e6]',
                ],
            ),
            (
                f'- row [ref=e1]:\n  - cell: {"w" * 100}\n  - button "Go" [ref=e2]',
                [
                    "- row [ref=e1]:",
                    f"  - text: {'w' * (snap.SUMMARY_CHARS - 1)}…",
                    '  - button "Go" [ref=e2]',
                ],
            ),
        ],
        ids=["clickable_card", "list_items", "long_text_is_clipped"],
    )
    def test_unnamed_context_carries_its_text(self, raw, expected):
        nodes = snap.clean(snap.parse(raw))
        assert text_of(nodes, interactive=True).splitlines() == expected


class TestTruncation:
    def test_it_cuts_between_lines_and_counts_what_is_left_out(self):
        nodes = cleaned("controls")
        full = snap.render(nodes)
        lines = full.text.splitlines()
        assert snap.render(nodes, max_chars=len(full.text)) == full
        cut = snap.render(nodes, max_chars=len("\n".join(lines[:5])) + 3)
        assert cut.text.splitlines() == lines[:5]
        assert (cut.cut_lines, cut.total_lines) == (len(lines) - 5, len(lines))
        assert cut.cut_refs == sum("[ref=" in line for line in lines[5:]) > 0
        assert full.fingerprints["e42"] == ("button", "Remove")
        assert set(cut.fingerprints) == {
            ref for ref in full.fingerprints if f"[ref={ref}]" in cut.text
        }

    def test_a_first_line_that_is_too_long_cuts_everything(self):
        nodes = snap.parse(f'- paragraph: {"x" * 50}\n- button "B" [ref=e1]')
        result = snap.render(nodes, max_chars=10)
        assert (result.text, result.cut_lines, result.cut_refs) == ("", 2, 1)


def test_boxes_go_back_on_lines_that_lost_their_ref():
    nodes, boxes = snap.split_boxes(
        snap.parse(
            "- list [ref=e1] [box=8,45,1264,42]:\n"
            "  - listitem [ref=e2] [box=48,45,1224,21]: One\n"
            "  - generic [ref=e3] [box=48,66,10,10]:\n"
            '    - button "Go" [ref=e4] [box=200,126,34,21]'
        )
    )
    assert "[box=" not in snap.to_text(nodes)
    shown = snap.to_text(snap.add_boxes(snap.clean(nodes), boxes))
    assert shown.splitlines() == [
        "- list [box=8,45,1264,42]:",
        "  - listitem [box=48,45,1224,21]: One",
        '  - button "Go" [ref=e4] [box=200,126,34,21]',
    ]
