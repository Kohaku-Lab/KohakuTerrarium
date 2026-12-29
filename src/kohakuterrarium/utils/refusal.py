"""One sentence for everything outside KT that said no, and the reason it gave.

The first line of an error is :meth:`Refusal.plain`. Models read it as it is, and
clients find it again with :func:`told_apart` to say it in the user's language.
"""

import re
from dataclasses import asdict, dataclass, fields
from typing import Any

from kohakuterrarium.launcher.outside import told

TITLES = {
    # the service of a model
    "key": "{service} does not accept the key",
    "sign_in": "{service} needs you to sign in",
    "expired": "Your sign-in at {service} has expired",
    "credit": "The account at {service} has no credit left",
    "limit": "The limit of the account at {service} is used up",
    "model": "{service} does not offer {model} to this account",
    "region": "{service} does not serve this country",
    "tools": "{model} at {service} cannot call any tools",
    "context": "The conversation is too long for {model}",
    "content": "{service} refuses to answer this",
    "picture": "{service} cannot use a picture in this conversation",
    "size": "The request is too big for {service}",
    "address": "What answers at the address of {service} is not a model service",
    "unreadable": "{service} sent an answer that KT cannot read",
    "busy": "{service} gets too many requests",
    "away": "{service} does not answer",
    "refused": "{service} refuses the request",
    # what tools, packages and searches ask
    "no_key": "No key for {service} is saved",
    "no_sign_in": "Nobody is signed in to {service}",
    "gone": "{service} has no such page",
    "blocked": "{service} does not let KT read this page",
    "empty": "The page of {service} has nothing that KT can read",
    "denied": "{service} does not let KT in without a valid sign-in",
    "program": "The program of {service} cannot be started",
    "ended": "The program of {service} stopped right away",
    "starting": "{service} has not answered yet",
    "no_server": "What answers at the address of {service} is not an MCP server",
    "repository": "{service} has no such repository, or it is private",
    # what stands in the way to any address
    **told.TITLES,
}
# What a turn can end with; the others are only met by tools, packages and searches.
OF_A_MODEL = (
    *("key", "sign_in", "expired", "program", "credit", "limit", "model", "region"),
    *(
        "tools",
        "context",
        "content",
        "picture",
        "size",
        "address",
        "unreadable",
        "busy",
        "away",
        "refused",
    ),
    *told.TITLES,
)
# Kinds that this computer noticed: the reason is not the words of the service.
NOTICED_HERE = (*told.TITLES, "program", "ended")

# The end of the name of an MCP server.
MCP = " (MCP)"

_SAID = "It said: "
_REASON = "The reason: "
_PLAIN = {
    kind: re.compile(
        re.escape(title)
        .replace(r"\{service\}", "(?P<service>.+?)")
        .replace(r"\{model\}", "(?P<model>.+?)")
        + rf"\.(?: (?:{_SAID}|{_REASON})(?P<said>.*))?"
    )
    for kind, title in TITLES.items()
}


@dataclass(frozen=True)
class Refusal:
    """One refusal: its ``kind``, whose it is and what the service ``said``.

    ``provider`` is the name in the settings, ``own`` whether the user entered its
    address, and ``page`` where the account is paid. ``note`` is what KT or a package
    adds, ``command`` signs in outside KT, and with ``again`` the message was not kept.
    """

    kind: str
    service: str
    provider: str = ""
    model: str = ""
    said: str = ""
    page: str = ""
    own: bool = False
    note: str = ""
    command: str = ""
    again: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {name: value for name, value in asdict(self).items() if value}

    @classmethod
    def of(cls, told: dict[str, Any]) -> "Refusal | None":
        """The one that :meth:`to_dict` gave; None when this KT does not know its kind."""
        if told.get("kind") not in TITLES:
            return None
        known = {f.name for f in fields(cls)}
        return cls(**{"service": "", **{k: v for k, v in told.items() if k in known}})

    def plain(self) -> str:
        """One line with the service's own words, for :func:`told_apart`, then the note."""
        title = TITLES[self.kind].format(service=self.service, model=self.model)
        lead = _REASON if self.kind in NOTICED_HERE else _SAID
        line = f"{title}. {lead}{self.said}" if self.said else f"{title}."
        return f"{line}\n{self.note}" if self.note else line


def told_apart(line: str) -> tuple[Refusal, str] | None:
    """The refusal that a line begins with :meth:`Refusal.plain`, and what follows it."""
    first, _, rest = line.partition("\n")
    for kind, pattern in _PLAIN.items():
        if found := pattern.fullmatch(first):
            names = {k: v for k, v in found.groupdict().items() if v}
            return Refusal(kind, names.pop("service", ""), **names), rest
    return None


__all__ = ["MCP", "NOTICED_HERE", "OF_A_MODEL", "TITLES", "Refusal", "told_apart"]
