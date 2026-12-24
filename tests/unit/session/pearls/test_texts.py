"""Unit tests for :mod:`kohakuterrarium.session.pearls.texts`."""

import pytest

from kohakuterrarium.session.pearls.texts import (
    EditError,
    apply_edits,
    carry_edits,
    changes_between,
    keep_text,
)
from kohakuterrarium.session.pearls.words import passage, seen_text
from kohakuterrarium.session.store import SessionStore


@pytest.mark.parametrize(
    "html, seen",
    [
        ("<h1>A</h1><p>b <i>c</i>d</p>e", "A\nb cd\ne"),
        ("<p>1 &lt; 2 &amp; 3</p>", "1 < 2 & 3"),
        ("<script>if (a < b) '</p>'</script><td>x</td><td>y</td>", "x\ny"),
        ("<svg><title>t</title><text>u</text></svg>", "u"),
        ("a</script><br/>b<!-- c -->", "a\nb"),
        ("a <![x[ b", "a"),
        ("<img src='data:image/png;base64,AAAA' alt='c'>d", "d"),
    ],
)
def test_a_page_counts_with_the_words_its_reader_sees(html, seen):
    assert seen_text(html) == seen


@pytest.mark.parametrize(
    "text, words, shown",
    [
        ("the\n" * 200 + "the wren sang", ["the", "wren", "sang"], "the wren sang"),
        ("wren wren\n" + "x" * 200 + "\na wren sang", ["wren", "sang"], "a wren"),
        ("words before it " * 9 + "wren", ["wren"], "…words before it wren"),
        ("字" * 90 + "鳥", ["鳥"], "…" + "字" * 12 + "鳥"),
        ("Straße", ["strasse"], "Straße"),
        (
            "if a:\n" + " " * 30 + "wren()\n" + " " * 32 + "x\ny",
            ["wren"],
            "wren()\n  x\ny",
        ),
        ("a+b (c", ["(c", "a+b"], "a+b (c"),
        ("editable\nthe table", ["table"], "the table"),
        ("editable\nthe tree", ["table"], "editable"),
    ],
)
def test_the_passage_is_where_the_words_stand_together(text, words, shown):
    assert passage(text, words).startswith(shown)


class TestEdits:
    def test_edits_apply_in_order(self):
        html = "<p>a</p><p>b</p>"
        out = apply_edits(
            html,
            [
                {"find": "<p>a</p>", "replace": "<p>A</p>"},
                {"find": "A", "replace": "Z"},
            ],
        )
        assert out == "<p>Z</p><p>b</p>"

    @pytest.mark.parametrize(
        "edits, message",
        [
            ([], "non-empty list"),
            ("x", "non-empty list"),
            (["x"], "must be an object"),
            ([{"find": ""}], "non-empty 'find'"),
            ([{"find": "zzz", "replace": ""}], "is not in the"),
            ([{"find": "p", "replace": "q"}], "matches 4 places"),
        ],
    )
    def test_bad_edits_fail_without_partial_changes(self, edits, message):
        with pytest.raises(EditError, match=message):
            apply_edits("<p>a</p><p>b</p>", edits)


class TestCarryEdits:
    BASE = "a\nb\nc\nd\ne\nf\n"

    @pytest.mark.parametrize(
        ("newest", "edits", "expected"),
        [
            ("a\nB\nc\nd\ne\nf\n", [("e", "E")], "a\nB\nc\nd\nE\nf\n"),
            ("x\na\nb\nc\nd\ne\ny\n", [("c\nd", "-")], "x\na\nb\n-\ne\ny\n"),
            ("x\na\nb\nc\nd\ny\n", [("c", "C"), ("C", "Z")], "x\na\nb\nZ\nd\ny\n"),
            # Changed, doubled, or the same words at another place.
            ("a\nB\nc\nd\ne\nf\n", [("b", "x")], None),
            ("a\nb\nc\nd\ne\nf\ne\n", [("e", "x")], None),
            ("x\ne\nb\nc\nd\ny\n", [("e", "x")], None),
            ("x\na\nb\nc\nd\ne\ny\n", [("c", "C"), ("f", "F")], None),
        ],
    )
    def test_only_what_the_newer_text_left_alone(self, newest, edits, expected):
        given = [{"find": find, "replace": new} for find, new in edits]
        assert carry_edits(self.BASE, newest, given) == expected

    def test_a_word_in_the_line_that_was_changed_elsewhere(self):
        edit = [{"find": "blue", "replace": "teal"}]
        carried = carry_edits("a blue bar", "a blue bar, wide", edit)
        assert carried == "a teal bar, wide"
        assert carry_edits("a blue bar", "the blue bar", edit) == "the teal bar"
        assert carry_edits("x", "y", None) is None

    def test_changes_are_told_as_a_diff(self):
        assert changes_between("a\nb\nc\nd\n", "a\nB\nc\nd\n") == (
            "@@ -1,3 +1,3 @@\n a\n-b\n+B\n c"
        )


class TestKeepText:
    def test_equal_text_is_one_file_per_kind(self, tmp_path):
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            doc, code = keep_text(store, "doc", "# é"), keep_text(store, "code", "# é")
            assert doc == keep_text(store, "doc", "# é") != code
            assert doc.startswith("pearls/docs/") and doc.endswith(".md")
            for path in (doc, code):
                assert (store.artifacts_dir / path).read_text("utf-8") == "# é"
            page = keep_text(store, "page", "<b>")
            assert page.startswith("apps/docs/") and page.endswith(".html")
        finally:
            store.close()

    def test_without_a_place_nothing_is_kept(self):
        class Full:
            def write_artifact(self, *_):
                raise OSError("disk full")

        assert keep_text(None, "doc", "x") == "" == keep_text(Full(), "doc", "x")
