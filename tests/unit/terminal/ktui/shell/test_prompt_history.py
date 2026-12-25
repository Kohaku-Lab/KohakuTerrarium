"""Prompts kept across runs, per creature."""

import os
import stat

import pytest

from kohakuterrarium.terminal.ktui.shell.prompt_history import KEPT, PromptHistory


@pytest.fixture
def open_history(tmp_path):
    return lambda name="solo": PromptHistory(name, tmp_path / "history")


class TestPromptHistory:
    def test_a_later_run_reads_what_was_typed(self, open_history):
        first = open_history()
        assert first.load() == []
        for text in ("one", "two\nlines", "日本語"):
            first.add(text)
        assert open_history().load() == ["one", "two\nlines", "日本語"]

    def test_creatures_do_not_share(self, open_history):
        open_history("a").add("for a")
        assert open_history("b").load() == []

    def test_repeats_blanks_and_leaving_are_not_kept(self, open_history):
        open_history().add("one")
        history = open_history()
        history.load()
        for text in ("one", "  ", "/exit", "two", "two"):
            history.add(text)
        assert open_history().load() == ["one", "two"]

    def test_the_file_is_cut_to_the_newest(self, open_history):
        history = open_history()
        for i in range(2 * KEPT + 5):
            history.add(f"n{i}")
        entries = open_history().load()
        assert len(entries) == KEPT and entries[-1] == f"n{2 * KEPT + 4}"
        assert len(history.path.read_text(encoding="utf-8").splitlines()) == KEPT

    def test_a_damaged_line_is_skipped(self, open_history):
        history = open_history()
        history.add("one")
        with history.path.open("a", encoding="utf-8") as f:
            f.write('"half\n42\n')
        open_history().add("two")
        assert open_history().load() == ["one", "two"]

    def test_a_name_cannot_leave_the_folder(self, open_history):
        history = open_history("../../etc/x y")
        history.add("one")
        assert history.path.parent.name == "history"
        assert open_history("../../etc/x y").load() == ["one"]

    def test_an_unwritable_folder_is_not_an_error(self, tmp_path):
        (tmp_path / "history").write_text("a file", encoding="utf-8")
        history = PromptHistory("solo", tmp_path / "history")
        history.add("one")
        assert history.load() == []

    def test_a_recalled_draft_is_the_newest_but_never_written(self, open_history):
        history = open_history()
        history.add("sent")
        assert history.recall("typed by mistake") == ["sent", "typed by mistake"]
        assert history.recall("typed by mistake") == ["sent", "typed by mistake"]
        assert open_history().load() == ["sent"]

    @pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
    def test_only_the_owner_can_read_the_file_and_its_rewritten_copy(
        self, open_history
    ):
        def mode() -> int:
            return stat.S_IMODE(history.path.stat().st_mode)

        history = open_history()
        history.add("one")
        assert mode() == 0o600

        # one that was made readable to others is closed again
        history.path.chmod(0o644)
        history.add("two")
        assert mode() == 0o600

        history.path.with_suffix(".tmp").touch(0o644)
        for i in range(2 * KEPT + 5):
            history.add(f"n{i}")
        assert len(open_history().load()) == KEPT
        assert mode() == 0o600
