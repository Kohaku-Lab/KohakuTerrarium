"""One sentence for everything outside KT that said no, and the reason it gave.

The first line of an error is :meth:`Refusal.plain`. Models read it as it is, and
clients find it again with :func:`told_apart` to say it in the user's language.
"""

import re
from dataclasses import asdict, dataclass, fields
from typing import Any

TITLES = {
    # the service of a model
    "key": "{service} does not accept the key",
    "sign_in": "The sign-in to {service} is no longer valid",
    "credit": "The account at {service} has no credit left",
    "limit": "The limit of the account at {service} is used up",
    "model": "{service} does not offer {model} to this account",
    "region": "{service} does not serve this country",
    "context": "The conversation is too long for {model}",
    "content": "{service} refuses to answer this",
    "picture": "{service} cannot use a picture in this conversation",
    "size": "The request is too big for {service}",
    "address": "What answers at the address of {service} is not a model service",
    "busy": "{service} gets too many requests",
    "away": "{service} does not answer",
    "refused": "{service} refuses the request",
    # what tools, packages and searches ask
    "no_key": "No key for {service} is saved",
    "no_sign_in": "Nobody is signed in to {service}",
    "unreached": "{service} cannot be reached",
    "gone": "{service} has no such page",
    "blocked": "{service} does not let KT read this page",
    "empty": "The page of {service} has nothing that KT can read",
    "denied": "{service} does not let KT in without a valid sign-in",
    "program": "The program of {service} cannot be started",
    "ended": "The program of {service} stopped right away",
    "no_server": "What answers at the address of {service} is not an MCP server",
    "repository": "{service} has no such repository, or it is private",
}
# Kinds that this computer noticed: the reason is not the words of the service.
NOTICED_HERE = ("unreached", "program", "ended")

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
    address, and ``page`` where the account is paid.
    """

    kind: str
    service: str
    provider: str = ""
    model: str = ""
    said: str = ""
    page: str = ""
    own: bool = False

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
        """The title and the service's own words in one line; see :func:`told_apart`."""
        title = TITLES[self.kind].format(service=self.service, model=self.model)
        lead = _REASON if self.kind in NOTICED_HERE else _SAID
        return f"{title}. {lead}{self.said}" if self.said else f"{title}."


def told_apart(line: str) -> tuple[Refusal, str] | None:
    """The refusal that a line begins with :meth:`Refusal.plain`, and what follows it."""
    first, _, rest = line.partition("\n")
    for kind, pattern in _PLAIN.items():
        if found := pattern.fullmatch(first):
            names = {k: v for k, v in found.groupdict().items() if v}
            return Refusal(kind, names.pop("service", ""), **names), rest
    return None


__all__ = ["NOTICED_HERE", "TITLES", "Refusal", "told_apart"]
