"""Unit tests for :mod:`kohakuterrarium.cli.resume.progress`."""

import asyncio
import io
import time

import pytest

from kohakuterrarium.cli.resume import resume as resume_mod
from kohakuterrarium.cli.resume import progress as resume_progress
from kohakuterrarium.cli.resume.progress import progress_line
from kohakuterrarium.session.migrations import ensure_latest_version
from kohakuterrarium.session.migrations.converting import reading_first
from kohakuterrarium.session.migrations.v4 import copying
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine import engine as engine_mod
from kohakuterrarium.utils.progress import report_progress


class Terminal(io.StringIO):
    def __init__(self, tty=True):
        super().__init__()
        self._tty = tty

    def isatty(self):
        return self._tty

    def rows(self):
        """What stays on the screen: a carriage return writes over the row."""
        out = []
        for row in self.getvalue().split("\n"):
            shown = ""
            for text in row.split("\r"):
                shown = text + shown[len(text) :]
            out.append(shown.rstrip())
        return [row for row in out if row]


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(resume_progress, "SHOWN_AFTER", 0.05)
    monkeypatch.setattr(resume_progress, "_REDRAW", 0.01)


def _wait_for(terminal, text):
    until = time.monotonic() + 10
    while text not in terminal.getvalue():
        assert time.monotonic() < until, terminal.getvalue()
        time.sleep(0.005)


@pytest.fixture
def old_session(tmp_path):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.init_meta("s", "agent", "/p", "/w", ["a"])
    store.append_event("a", "user_message", {"content": "hello"})
    store.meta["format_version"] = 3
    store.close()
    return path


def test_a_conversion_shows_its_steps_in_one_line(quick, old_session, monkeypatch):
    terminal = Terminal()
    seal = copying._seal

    def slow(building, packed):
        _wait_for(terminal, "Converting 88%")
        seal(building, packed)

    monkeypatch.setattr(copying, "_seal", slow)
    with progress_line(old_session, terminal):
        with reading_first(old_session):
            _wait_for(terminal, "Converting 0%")
        # Seen already, so its own length does not matter.
        monkeypatch.setattr(resume_progress, "SHOWN_AFTER", 3600)
        ensure_latest_version(old_session)
        report_progress("loading")
        _wait_for(terminal, "Restoring creatures")
        assert len(terminal.rows()) == 2
    _told, left = terminal.rows()
    assert left.startswith("Session converted to the present format in ")
    assert left.endswith("s.kohakutr stays as it was.")


def test_a_quick_conversion_shows_nothing(old_session, monkeypatch):
    # However long it takes on this computer.
    monkeypatch.setattr(resume_progress, "SHOWN_AFTER", 3600)
    terminal = Terminal()
    with progress_line(old_session, terminal):
        ensure_latest_version(old_session)
        report_progress("loading")
    assert terminal.getvalue() == ""


def test_outside_a_terminal_each_step_is_a_row_once(quick, tmp_path):
    terminal = Terminal(tty=False)
    steps = {"opening": "Opening", "copying": "Converting", "loading": "Restoring"}
    with progress_line(tmp_path / "s", terminal):
        for step, words in steps.items():
            report_progress(step)
            _wait_for(terminal, words)
    first = [row.split()[0] for row in terminal.rows()]
    assert first == ["Opening", "KT", "Converting", "Restoring", "Session"]


def test_a_conversion_that_failed_is_not_told_as_done(quick, tmp_path):
    terminal = Terminal()
    with pytest.raises(RuntimeError):
        with progress_line(tmp_path / "s", terminal):
            report_progress("migrating")
            _wait_for(terminal, "Converting")
            raise RuntimeError("damaged")
    assert "stays as it was" not in terminal.getvalue()


def test_a_resume_in_the_terminal_shows_them(quick, old_session, monkeypatch, capsys):
    class Engine:
        @staticmethod
        async def resume(*_args, **_kwargs):
            def convert():
                report_progress("migrating", 1, 2)
                time.sleep(0.3)

            await asyncio.to_thread(convert)
            raise RuntimeError("far enough")

    monkeypatch.setattr(engine_mod, "Terrarium", Engine)
    with pytest.raises(RuntimeError, match="far enough"):
        asyncio.run(resume_mod._run(old_session, None, None, "ktui"))
    assert "Converting" in capsys.readouterr().err
