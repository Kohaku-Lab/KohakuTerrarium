"""A place a creature works at, and the text that names it."""

import re
from dataclasses import dataclass, replace

from kohakuterrarium.hypha.errors import PlaceTextError

SSH, CONTAINER, CALLED = "ssh", "container", "called"
# Of a new container: Debian with Python, pip, Git and compilers; an official image.
IMAGE = "python:3.13-trixie"
_CONTAINER_NAME = re.compile(r"[A-Za-z0-9][\w.-]*")
# Without the signs of a shell: KT shows commands with it for the user to paste.
_SIGN = r"[^\s@/'\"`$;&|<>(){}\\*?!#^]"
_LOGIN = re.compile(rf"(?:(?![:-])(?:(?!:){_SIGN})+@)?[A-Za-z0-9_]{_SIGN}*")
_PORT = re.compile(r"(.+?):(\d{1,5})")
# The port behind a host, and a folder behind that.
_PORT_FIRST = re.compile(r"(\d{2,5})(?::?([/~].*))?")
_NAMED = re.compile(r"([^<>\n]*?)\s*<([^\n]+)>")
FORMS = (
    "Write user@host, a name of your SSH config, container:NAME or a place you saved, "
    "each with :/folder behind it if you like"
)


@dataclass(frozen=True)
class Place:
    """Where a creature works: a way, whom it reaches, and a folder there.

    ``folder`` is empty for the home of the user there. ``name`` is what people call
    the place and takes no part in what it is.
    """

    kind: str
    target: str
    folder: str = ""
    name: str = ""

    @property
    def base(self) -> str:
        """The place without its folder: what one line leads to."""
        if self.kind != SSH:
            return f"{self.kind}:{self.target}"
        return f"ssh://{self.target}" if _PORT.fullmatch(self.target) else self.target

    @property
    def text(self) -> str:
        """The place as it is written in a config."""
        if not self.folder:
            return self.base
        if self.base.startswith("ssh://"):
            return self.base + "/" + self.folder.lstrip("/")
        return f"{self.base}:{self.folder}"

    @property
    def written(self) -> str:
        """The place with its name, as a session keeps it: ``Station <dev@host:/srv>``."""
        return f"{self.name} <{self.text}>" if self.name else self.text

    @property
    def label(self) -> str:
        """What people read."""
        return self.name or self.target

    @property
    def named_folder(self) -> str:
        """The folder as the user named it; ``~`` for the home there."""
        return self.folder or "~"

    def at(self, folder: str) -> "Place":
        """The same place with another folder."""
        return replace(self, folder=folder)

    def ssh_target(self) -> tuple[str, str]:
        """What ``ssh`` takes as destination, and the port, which may be empty."""
        found = _PORT.fullmatch(self.target)
        return (found[1], found[2]) if found else (self.target, "")


def files_node(home: str | None, base: str) -> str:
    """How lists and the page name whose files a creature works on: the node ``home`` it
    lives on, or with a ``base`` the place its tools work at, as reached from there."""
    return f"at:{home or '_host'}/{base}" if base else home or ""


def parse_place(text: str, saved: dict[str, "Place"] | None = None) -> Place:
    """The place ``text`` names, also with a name as :attr:`Place.written` gives it.

    ``saved`` has places by the name the user gave them.

    Raises :class:`PlaceTextError`.
    """
    text = str(text or "").strip()
    if not text or "\n" in text:
        raise PlaceTextError(f"This names no place. {FORMS}")
    if named := _NAMED.fullmatch(text):
        return replace(parse_place(named[2]), name=named[1])
    for name, place in sorted((saved or {}).items(), key=lambda one: -len(one[0])):
        if text == name:
            return replace(place, name=name)
        if text.startswith(name + ":"):
            return replace(place, name=name, folder=_folder(text[len(name) + 1 :]))
    if text.startswith("ssh://"):
        target, slash, folder = text[6:].partition("/")
        whole = folder if folder.startswith("~") else slash + folder
        return Place(SSH, _login(target), _folder(whole if folder else ""))
    for kind in (CONTAINER, CALLED):
        if text.startswith(f"{kind}:"):
            target, _, folder = text[len(kind) + 1 :].partition(":")
            if not _CONTAINER_NAME.fullmatch(target):
                raise PlaceTextError(f"{target!r} is no name that can be used. {FORMS}")
            return Place(kind, target, _folder(folder))
    target, _, folder = text.partition(":")
    if port := _PORT_FIRST.fullmatch(folder):
        target, folder = f"{target}:{port[1]}", port[2] or ""
    return Place(SSH, _login(target), _folder(folder))


def _login(target: str) -> str:
    if not _LOGIN.fullmatch(target):
        raise PlaceTextError(f"{target!r} is no login. {FORMS}")
    return target


def _folder(text: str) -> str:
    text = text.strip()
    if text in ("", "~", "~/"):
        return ""
    if "\0" in text or "\\" in text or re.match(r"[A-Za-z]:", text):
        raise PlaceTextError(f"{text!r} is no folder of a Linux or macOS computer")
    if text[0] not in "/~":
        text = f"~/{text}"
    return text if text == "/" else text.rstrip("/")


__all__ = ["CALLED", "CONTAINER", "IMAGE", "SSH", "Place", "files_node", "parse_place"]
