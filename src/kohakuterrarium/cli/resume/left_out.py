"""What ``kt resume`` asks about a session from elsewhere."""

import sys
import warnings
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.command_words.standing import (
    ELSEWHERE,
    WITH_OPTION,
    part_line,
    parts_in,
)
from kohakuterrarium.cli.resume.missing_pictures import agreed
from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.network.address import named

would_go_without = deferred("kohakuterrarium.session.resume.looking:would_go_without")
_not_restored = deferred_module("kohakuterrarium.terrarium.resume.not_restored")
_servers = deferred_module("kohakuterrarium.terminal.ktui.remote.servers")


def ask_about_parts(
    path: Path,
    pwd: str | None,
    *,
    asks: bool,
    guard_defaults: Mapping[str, Any] | None = None,
) -> bool:
    """Whether to use what only the file of a session names.

    It is listed first. With ``pwd`` its folder is chosen already. Without a person to
    ask, the session goes on with what is here. ``guard_defaults`` are what the user has
    new creatures start with, by plugin.
    """
    parts = [
        part
        for part in would_go_without(path, guard_defaults)
        if part.kind != "folder" or not pwd
    ]
    # The resume need not say it again.
    warnings.simplefilter("ignore", _not_restored.LeftOutWarning)
    if not parts:
        return False
    _list(part.row() for part in parts)
    if asks and is_terminal(sys.stdin):
        return agreed("Use all of it in this session, from now on? [y/N] ")
    print(say(WITH_OPTION, option="--all-parts"), file=sys.stderr)
    return False


def parts_there(
    http: Any, session_id: str, *, all_parts: bool, by_script: bool
) -> tuple[str, str]:
    """Use what a session that runs in a server goes without, with ``all_parts``.

    Its id from then on, and why the server refused. A script (``by_script``) reads what
    is left out; ktui shows it to a person.
    """
    path = f"/api/sessions/active/{named(session_id)}"
    answer = http.get(f"{path}/creatures")
    if not answer.is_success:
        return session_id, _servers.refusal(answer)
    parts = parts_in(one for row in answer.json() for one in row.get("standing") or ())
    if not parts:
        return session_id, ""
    if all_parts:
        answer = http.post(f"{path}/use-all-parts")
        if not answer.is_success:
            return session_id, _servers.refusal(answer)
        return str(answer.json()["session_id"]), ""
    if by_script:
        _list(parts)
        print(say(WITH_OPTION, option="--all-parts"), file=sys.stderr)
    return session_id, ""


def _list(parts: Iterable[Mapping[str, str]]) -> None:
    print(say(ELSEWHERE), file=sys.stderr)
    for part in parts:
        print(f"  {part_line(part, say)}", file=sys.stderr)


__all__ = ["ask_about_parts", "parts_there"]
