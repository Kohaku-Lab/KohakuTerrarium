"""The ``kt`` command run in the test's own process, for steps between HTTP calls."""

import builtins
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from kohakuterrarium.cli import main


def kt_here(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., str]:
    """A function that runs ``kt *args`` and gives what it printed.

    ``answers`` are typed at its questions; ``ends`` is the exit code it must have.
    """

    def run(*args: str, answers: tuple[str, ...] = (), ends: int = 0) -> str:
        typed = iter(answers)
        with monkeypatch.context() as patch:
            patch.setattr(sys, "argv", ["kt", *args])
            patch.setattr(builtins, "input", lambda _question="": next(typed))
            capsys.readouterr()
            code = main()
        said = capsys.readouterr().out
        assert code == ends, f"kt {args}: {said}"
        return said

    return run


def editor_that_adds(folder: Path, text: str) -> str:
    """The ``$EDITOR`` line of an editor that adds ``text`` at the end of the file.

    Its path holds a space, as the one of an installed program often does.
    """
    script = folder / "my editor" / "add.py"
    script.parent.mkdir(exist_ok=True)
    script.write_text(
        "import sys\n"
        "with open(sys.argv[-1], 'a', encoding='utf-8') as file:\n"
        f"    file.write({text!r})\n",
        encoding="utf-8",
    )
    return f'"{sys.executable}" "{script}"'
