"""What is said about a saved session on leaving."""

from kohakuterrarium.terrarium.engine.cli.ktui_support import resume_note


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
