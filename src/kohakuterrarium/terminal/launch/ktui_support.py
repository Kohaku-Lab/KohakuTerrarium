"""Whether the installed kohakutui can run ktui, checked before anything imports ktui.

kohakutui comes with the ``ktui`` extra, the release trees and the one-line installers;
plain ``pip install kohakuterrarium`` leaves it out, so KT runs without it. The check looks
for the features ktui uses rather than a version, so any source checkout that has them passes.
"""

import importlib
import re
import sys
from inspect import signature
from operator import attrgetter
from pathlib import Path
from types import ModuleType

from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.install.words import say as say_install
from kohakuterrarium.utils.switches import RENDERER
from kohakuterrarium.utils.wording.language import system_language

add_command = deferred("kohakuterrarium.utils.install.kind:add_command")
Say = deferred("kohakuterrarium.builtins.command_words:Say")
normalize_session_stem = deferred(
    "kohakuterrarium.session.files:normalize_session_stem"
)

# what ktui uses of kohakutui: names, and parameters of ``App``
REQUIRED = ("Matrix", "Frame", "Heatmap", "App.open_url", "App(report_keys)")


def _has(module: ModuleType, name: str) -> bool:
    name, _, parameter = name.rstrip(")").partition("(")
    try:
        found = attrgetter(name)(module)
        return not parameter or parameter in signature(found).parameters
    except (AttributeError, TypeError):
        return False


def ktui_unavailable() -> str | None:
    """Why ``--mode ktui`` cannot run here, or None when it can."""
    try:
        module = importlib.import_module("kohakutui")
    except ImportError:
        needed = (
            "The terminal UI needs kohakutui, which is not installed. Install it with:"
        )
        return f"{say_install(needed)}\n  {add_command('kohakutui', 'ktui')}"
    return ktui_too_old(module)


def ktui_too_old(module: ModuleType | None = None) -> str | None:
    """Why the kohakutui that is installed cannot run ktui; None without one."""
    module = module or sys.modules.get("kohakutui")
    if module is None or all(_has(module, name) for name in REQUIRED):
        return None
    needed = "The terminal UI needs a newer kohakutui than {version}. Install it with:"
    version = getattr(module, "__version__", "?")
    command = add_command("kohakutui", "ktui")
    return f"{say_install(needed, version=version)}\n  {command}"


# A title that every shell takes between double quotes as it is written.
_TYPED_AS_IT_IS = re.compile(r"""(?![-@\s])[^"“”„$`\\!%^\r\n]{1,60}(?<!\s)""")
_ONE_WORD = re.compile(r"[\w./:@~-]+")


def typed_session(path: Path, root: Path, title: str = "") -> str:
    """How the saved session at ``path`` is typed in a command: its title when it is in the
    session folder ``root``, else its path."""
    session = str(path)
    if path.parent.resolve() in (root.resolve(), (root / MIRROR_FOLDER).resolve()):
        typed = _TYPED_AS_IT_IS.fullmatch(title)
        session = title if typed else normalize_session_stem(path)
    return session if _ONE_WORD.fullmatch(session) else f'"{session}"'


def resume_note(path: Path, root: Path, title: str = "", shown: str = "") -> str:
    """What is said about a saved session on the way out: what it is called and the
    command that resumes it, by title when it is in the session folder ``root``, else by
    path. ``shown`` is what the lists call a session without a title."""
    session = typed_session(path, root, title)
    say = Say(system_language())
    kept = 'Session "{title}" saved. To resume:'
    called = title or (shown if len(shown) <= 60 else f"{shown[:59]}…")
    saved = say(kept, title=called) if called else say("Session saved. To resume:")
    return f"{saved}\n  kt resume {session}"


# ``kt-ui --inline|--hybrid|--fullscreen``: the renderer for this run, over the saved one
RENDERER_ENV = RENDERER.name

# a session ktui's /resume chose: the launcher that started ktui resumes it once ktui left
_next_session: str | None = None
_next_note = ""


def request_session(path: str, note: str = "") -> None:
    """Asks the launcher to resume ``path`` after the current session ends; ``note`` is
    said there."""
    global _next_session, _next_note
    _next_session, _next_note = path, note


# a session that goes on in the KT server, and the command it begins with there
_next_in_server: tuple[str, str] | None = None


def request_in_server(path: str, first: str) -> None:
    global _next_in_server
    _next_in_server = path, first


def goes_on_in_server() -> bool:
    """Whether the session that ktui just left is needed by the KT server."""
    return _next_in_server is not None


# a session that runs in a KT server: its address, its id and the creature to show
_next_there: tuple[str, str, str] | None = None


def request_there(url: str, session_id: str, creature: str = "") -> None:
    """Asks the launcher to attach to a session of the server at ``url`` after this one."""
    global _next_there
    _next_there = (url, session_id, creature)


# a creature ktui's setup chose, started by the same launcher
_next_creature: str | None = None
_next_draft = ""
_next_folder = ""


def request_creature(ref: str, draft: str = "", folder: str = "") -> None:
    """Asks the launcher to start ``ref`` after the current session ends.

    ``draft`` is typed into its input box. It works in ``folder``, or where the
    launcher was started.
    """
    global _next_creature, _next_draft, _next_folder
    _next_creature, _next_draft, _next_folder = ref, draft, folder


# the session that starts next is shown as the one before was
_full_screen = False


def keep_full_screen(shown: bool) -> None:
    """Whether the session that starts next opens in full screen, as this one was left."""
    global _full_screen
    _full_screen = shown


def take_full_screen() -> bool:
    global _full_screen
    shown, _full_screen = _full_screen, False
    return shown


def take_next_folder() -> str:
    """The folder of the creature that starts now (once); empty for this one."""
    global _next_folder
    folder, _next_folder = _next_folder, ""
    return folder


def take_next_note() -> str:
    """What the session that starts now says first (once)."""
    global _next_note
    note, _next_note = _next_note, ""
    return note


def take_next_in_server() -> tuple[str, str] | None:
    """The session that ktui asked to go on in the KT server and the command it begins
    with there (once), or None."""
    global _next_in_server
    asked, _next_in_server = _next_in_server, None
    return asked


def take_next_there() -> tuple[str, str, str] | None:
    """The session in a server that ktui asked to show next (once), or None."""
    global _next_there
    there, _next_there = _next_there, None
    return there


def take_next_draft() -> str:
    """The text for the input box of the session that starts now (once)."""
    global _next_draft
    draft, _next_draft = _next_draft, ""
    return draft


def take_next_creature() -> str | None:
    """The creature ktui asked to start next (once), or None."""
    global _next_creature
    ref, _next_creature = _next_creature, None
    return ref


def take_next_session() -> str | None:
    """The session ktui asked to resume next (once), or None."""
    global _next_session
    path, _next_session = _next_session, None
    return path


__all__ = [
    "goes_on_in_server",
    "RENDERER_ENV",
    "resume_note",
    "typed_session",
    "keep_full_screen",
    "ktui_too_old",
    "ktui_unavailable",
    "request_creature",
    "request_in_server",
    "request_session",
    "request_there",
    "take_next_creature",
    "take_full_screen",
    "take_next_draft",
    "take_next_folder",
    "take_next_in_server",
    "take_next_note",
    "take_next_session",
    "take_next_there",
]
