"""What ``kt resume`` asks when pictures of the saved conversation are gone."""

import sys
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.cli.asking import asked, tell
from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.console import is_terminal

if TYPE_CHECKING:
    from kohakuterrarium.session.resume.images import MissingImagesPolicy


class NotRepaired(Exception):
    """The session is not resumed; ``code`` is the exit code."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def agreed(question: str) -> bool:
    return asked(say(question)).lower() in {"y", "yes"}


def ask_about(
    detail: Mapping[str, Any], policy: "MissingImagesPolicy | None"
) -> str | None:
    """What to go on with: the confirmation that puts a note in place of the pictures, or
    None to look for them again. ``detail`` is that of a ``ResumeImageReport``; with a
    ``policy`` nobody is asked. Raises :class:`NotRepaired`."""
    n = detail["total"]
    gone = "{n} picture of this session is no longer there:"
    more = "{n} pictures of this session are no longer there:"
    print(say(gone if n == 1 else more, n=n), file=sys.stderr)
    for image in detail["examples"]:
        at = image["turn_index"]
        turn = f" ({say('turn {n}', n=at)})" if at else ""
        print(f"  {image['namespace']}{turn}: {image['url']}", file=sys.stderr)
    confirmation = detail.get("confirmation")
    replaceable = confirmation and detail["repairable"] == detail["total"]
    if policy in ("ignore", "warn") and replaceable:
        return confirmation
    if policy is not None or not is_terminal(sys.stdin):
        raise NotRepaired(1)
    if not replaceable:
        print(say("Put the missing files back before going on."), file=sys.stderr)
        if agreed("Look again? [y/N] "):
            return None
    elif agreed("Put a note in place of the missing pictures and go on? [y/N] "):
        return confirmation
    tell(say("Resume cancelled."))
    raise NotRepaired(0)


__all__ = ["NotRepaired", "agreed", "ask_about"]
