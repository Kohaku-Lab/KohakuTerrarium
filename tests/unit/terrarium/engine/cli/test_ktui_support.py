"""Which kohakutui can run ktui, and what is said about a saved session on leaving."""

import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    ktui_unavailable,
    resume_note,
)


class TestKtuiUnavailable:
    def test_the_library_ktui_is_written_for_can_run_it(self):
        pytest.importorskip("kohakutui")
        assert ktui_unavailable() is None

    def test_an_older_one_is_named_with_what_it_lacks(self, monkeypatch):
        old = SimpleNamespace(
            __version__="0.2.0", Matrix=1, Heatmap=1, App=SimpleNamespace(open=1)
        )
        monkeypatch.setitem(sys.modules, "kohakutui", old)
        why = ktui_unavailable()
        assert "0.2.0 is too old (no Frame, App.open_url, App(report_keys))" in why
        assert "pip install" in why

    def test_none_at_all_says_how_to_get_it(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "kohakutui", None)
        assert "kohakutui is not installed" in ktui_unavailable()


class TestResumeNote:
    def test_title_and_command(self, tmp_path):
        note = resume_note("ktui", tmp_path / "solo_1.kohakutr", tmp_path, "Fix it")
        assert note == 'Session "Fix it" saved. To resume:\n  kt-ui resume solo_1'

    def test_untitled_in_another_surface(self, tmp_path):
        note = resume_note("cli", tmp_path / "solo_1.kohakutr", tmp_path)
        assert note == "Session saved. To resume:\n  kt resume solo_1"

    def test_a_file_elsewhere_is_named_by_its_path(self, tmp_path):
        path = tmp_path / "my work" / "a.kohakutr"
        note = resume_note("ktui", path, tmp_path / "sessions")
        assert note.endswith(f'kt-ui resume "{path}"')
