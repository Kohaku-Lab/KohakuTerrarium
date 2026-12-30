"""The folder that ``kt triage`` gives to an agent: the facts of this KT, and the playbook.

Every function here is blocking.
"""

import json
import os
import platform
import sys
import tempfile
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple

import kohakuterrarium
from kohakuterrarium.errors import NoHomeError
from kohakuterrarium.hosting.installs.version import (
    detect_install_source,
    get_git_info,
    get_package_version,
)
from kohakuterrarium.utils.config_dir import (
    config_dir,
    config_path,
    saved_sessions_dir,
    server_run_dir,
)
from kohakuterrarium.utils.file.private import SECRET_PLACES
from kohakuterrarium.utils.logging import log_dir
from kohakuterrarium.utils.network.host_api import ports
from kohakuterrarium.utils.process.identity import Match, match

CONTEXT_FILE = "context.md"
PLAYBOOK_FILE = "triage-playbook.md"
_PLAYBOOK = Path(__file__).with_name("PLAYBOOK.md")
_FOLDER = "triage"
_UNKNOWN = "not known"


class Written(NamedTuple):
    """What was written for the agent."""

    folder: Path
    playbook: Path
    context: Path


def write_folder(trouble: Sequence[str] = ()) -> Written:
    """Write a new folder below the config folder, or a temporary one if that is closed.

    ``trouble`` is what keeps the rest of KT from starting.
    """
    now = datetime.now(timezone.utc)
    folder, refused = _new_folder(f"{now:%Y-%m-%dT%H-%M-%S-%f}")
    context = _context(now, trouble, refused)
    written = Written(folder, folder / PLAYBOOK_FILE, folder / CONTEXT_FILE)
    written.context.write_text(context, encoding="utf-8")
    written.playbook.write_bytes(_PLAYBOOK.read_bytes())
    return written


def _new_folder(name: str) -> tuple[Path, str]:
    """A new folder, and why it is not below the config folder."""
    try:
        folder = config_dir() / _FOLDER / name
        folder.mkdir(parents=True)
    except (OSError, NoHomeError) as exc:
        return Path(tempfile.mkdtemp(prefix="kt-triage-")), str(exc)
    return folder, ""


def _context(now: datetime, trouble: Sequence[str], refused: str) -> str:
    home, run = config_path(), server_run_dir()
    sessions = home / "sessions" if refused else saved_sessions_dir()
    facts = {
        "Written": f"{now:%Y-%m-%d %H:%M} UTC, by `kt triage`",
        "Version of this `kt`": f"{get_package_version()} (the fault may have been in another one)",
        "Installed": detect_install_source(),
        "Source checkout": _checkout(),
        "Code": Path(kohakuterrarium.__file__).parent,
        "Python": f"{platform.python_version()}, {sys.executable}",
        "System": f"{platform.system()} {platform.release()} {platform.version()} "
        f"({platform.machine()})",
        "Server": _server(run),
        "Config folder cannot be written": refused,
    }
    paths = {
        "Config folder": home,
        "Logs, one file for each process": log_dir(),
        "Log of the background server": run / "web.log",
        "Log of the desktop app": home / "app.log",
        "Installed versions (`active` names the one in use)": home / "runtime",
        "Packages": home / "packages",
        "Saved sessions (conversations, SQLite)": sessions,
        "Source to clone into": home / _FOLDER / "source",
    }
    parts = ["# This KohakuTerrarium", _listed(facts)]
    if trouble:
        parts += [
            "## Why `kt` does not start",
            "Every other `kt` command ends with this:",
            "\n".join(("```", *trouble, "```")),
        ]
    parts += ["## Paths", _listed(paths)]
    parts += [
        "## Never read these",
        "They hold keys, tokens or logins, and so does every copy of them whose name "
        "begins the same. That one is there, or when it was changed, may be looked at.",
        "\n".join(f"- {place}" for place in _secret_places(home, run)),
    ]
    return "\n\n".join(parts) + "\n"


def _listed(facts: dict[str, Any]) -> str:
    return "\n".join(f"- {name}: {said}" for name, said in facts.items() if said)


def _secret_places(home: Path, run: Path) -> list[Path]:
    """Everything of KT on this computer that holds secrets."""
    places = [home / name for name in SECRET_PLACES]
    if (state := run / "web.json") not in places:
        places.append(state)
    # The other workers of this computer, each with a config folder of its own.
    places.append(home.with_name(f"{home.name}-workers"))
    places.append(Path(os.environ.get("KT_LINK_HOME") or "~/.kt-link").expanduser())
    if os.name != "nt":
        places.append(Path("/etc/kohakuterrarium"))
    return places


def _checkout() -> str:
    """The branch and commit of the source KT runs from, empty for an install."""
    git = get_git_info()
    if not git.get("available"):
        return ""
    return f"{git['branch']} at {git['summary']}"


def _server(run: Path) -> str:
    """Whether a KT server runs here, and where."""
    try:
        state = json.loads((run / "web.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state = state if isinstance(state, dict) else {}
    pid = state.get("pid")
    known = (
        f"{state.get('url') or _UNKNOWN}, version {state.get('version') or _UNKNOWN}"
    )
    if isinstance(pid, int) and pid > 0:
        match match(pid, state.get("process"), _time(state.get("started_at"))):
            case Match.SAME:
                return f"runs in the background at {known}, process {pid}"
            case Match.UNKNOWN:
                return f"perhaps runs in the background at {known}, process {pid}"
    if open_ports := ports():
        named = ", ".join(map(str, open_ports))
        return f"runs, not as background server; ports on 127.0.0.1: {named}"
    if state:
        return f"does not run; the background server that ended was at {known}"
    return "does not run"


def _time(text: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


__all__ = ["CONTEXT_FILE", "PLAYBOOK_FILE", "Written", "write_folder"]
