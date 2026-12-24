"""The switches KT reads from its environment, and the words each of them understands.

A value nobody knows counts as not given, and :func:`unread` names it for whoever
started KT.
"""

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

YES = frozenset({"1", "true", "yes", "on"})
NO = frozenset({"0", "false", "no", "off"})


def yes_or_no(value: Any) -> bool | None:
    """What ``value`` says in words, as a number or as a bool; None for anything else."""
    word = str(value).strip().lower()
    return True if word in YES else False if word in NO else None


@dataclass(frozen=True)
class Switch:
    """One variable: a yes or no, one word of ``choices``, or a whole ``number``.

    ``yes`` and ``no`` are the choices that a plain yes or no means, where one does.
    """

    name: str
    choices: tuple[str, ...] = ()
    yes: str = ""
    no: str = ""
    number: bool = False

    def understood(self, value: Any) -> Any | None:
        """What ``value`` means here; None when it means nothing."""
        word = str(value).strip().lower()
        if self.number:
            return int(word) if word.isdecimal() else None
        plain = yes_or_no(value)
        if not self.choices:
            return plain
        word = word.replace("-", "_")
        if word in self.choices:
            return word
        return None if plain is None else (self.yes if plain else self.no) or None

    def read(self, default: Any = None, stored: Any = None) -> Any:
        """What the environment says, else what was ``stored``, else ``default``."""
        for value in (os.environ.get(self.name), stored):
            if (
                value not in (None, "")
                and (known := self.understood(value)) is not None
            ):
                return known
        return default

    @property
    def takes(self) -> str:
        """The values to choose from, as a person types them."""
        if self.number:
            return "0, 1, 2 …"
        return ", ".join(self.choices or ("true", "false"))


ACCOUNTS = Switch(
    "KT_AUTH_MULTI_USER", ("off", "optional", "required"), yes="required", no="off"
)
REGISTRATION = Switch("KT_AUTH_REGISTRATION", ("open", "invite_only", "admin_only"))
LOOPBACK_BYPASS = Switch("KT_AUTH_LOOPBACK_BYPASS")
REFUSE_PUBLIC = Switch("KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN")
SESSION_EXPIRE_HOURS = Switch("KT_AUTH_SESSION_EXPIRE_HOURS", number=True)
SESSION_IDLE_MINUTES = Switch("KT_AUTH_SESSION_IDLE_MINUTES", number=True)
BCRYPT_ROUNDS = Switch("KT_AUTH_BCRYPT_ROUNDS", number=True)
AUTO_RESUME = Switch("KT_AUTO_RESUME")
LOG_STDERR = Switch("KT_LOG_STDERR")
NODE_PROCESS = Switch("KT_NODE_PROCESS", ("same", "separate"))
RENDERER = Switch("KT_KTUI_RENDERER", ("inline", "hybrid", "fullscreen"))
SANDBOX_UNLOCK = Switch("KT_SANDBOX_ALLOW_UNLOCK")
SECRET_STORE = Switch("KT_SECRET_STORE", ("file", "keychain"))
SUMMARY_SOURCE = Switch(
    "KT_SESSION_SUMMARY_SOURCE", ("llm", "compaction", "heuristic", "off"), no="off"
)

SWITCHES = (
    ACCOUNTS,
    REGISTRATION,
    LOOPBACK_BYPASS,
    REFUSE_PUBLIC,
    SESSION_EXPIRE_HOURS,
    SESSION_IDLE_MINUTES,
    BCRYPT_ROUNDS,
    AUTO_RESUME,
    LOG_STDERR,
    NODE_PROCESS,
    RENDERER,
    SANDBOX_UNLOCK,
    SECRET_STORE,
    SUMMARY_SOURCE,
)


@dataclass(frozen=True)
class Unread:
    """A value that means nothing where it stands: ``setting`` as it was given."""

    setting: str
    takes: str


def unread(
    given: Mapping[str, Any] | None = None,
    switches: Iterable[tuple[str, Switch]] = (),
) -> list[Unread]:
    """The values nobody knows in the environment, or in ``given`` by the names there."""
    values = os.environ if given is None else given
    named = switches if given is not None else [(one.name, one) for one in SWITCHES]
    return [
        Unread(f"{name}={values[name]}", switch.takes)
        for name, switch in named
        if values.get(name) not in (None, "")
        and switch.understood(values[name]) is None
    ]


__all__ = ["SWITCHES", "Switch", "Unread", "unread", "yes_or_no"]
