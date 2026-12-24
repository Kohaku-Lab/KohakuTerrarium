"""The parts a system prompt is composed of, each known by a key."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import blake2b

LABEL_CHARS = 80
_HEADING_RE = re.compile(r"^(?=## )", re.MULTILINE)
_MARKER_RE = re.compile(r"<!--.*?-->", re.DOTALL)

# The part that comes from the creature's own ``system.md``.
BASE = "base"
# A prompt set as a whole, which stands instead of every part KT composes.
WHOLE = "whole"
# Begins the keys of the parts that KT manages while the creature runs.
MANAGED = "section:"
# Begins the key of what a plugin gives with ``get_prompt_content``.
PLUGIN = "plugin:"


def digest(text: str) -> str:
    """A short fingerprint of ``text``."""
    return blake2b(text.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


@dataclass(frozen=True, slots=True)
class Section:
    """One part of a system prompt.

    ``group`` is the heading that neighbours of the same group share, with the
    space behind it, and ``joint`` stands between two of them. ``same_as`` is the
    text that decides whether the part changed, when that is not ``text``.
    """

    key: str
    text: str
    group: str = ""
    joint: str = "\n\n"
    same_as: str | None = None

    @property
    def digest(self) -> str:
        """The fingerprint that tells one state of the part from another."""
        return digest(self.text if self.same_as is None else self.same_as)

    @property
    def plain(self) -> str:
        """The text without marker comments."""
        return _MARKER_RE.sub("", self.text).strip()

    @property
    def label(self) -> str:
        """What the part is called when its text is not repeated."""
        for line in self.plain.splitlines():
            if name := line.strip().lstrip("#-* ").strip():
                name = name.replace("**", "")
                return name if len(name) <= LABEL_CHARS else name[:LABEL_CHARS] + "..."
        return self.key


def compose(sections: Iterable[Section]) -> str:
    """The text of ``sections``, a group's heading once before its parts."""
    text, group = "", ""
    for section in sections:
        if not section.text.strip():
            continue
        within = bool(section.group) and section.group == group
        if text:
            text = text.rstrip() + (section.joint if within else "\n\n")
        text += section.text if within else section.group + section.text
        group = section.group
    return text


def by_heading(key: str, text: str) -> list[Section]:
    """``text`` as one section for each of its ``##`` headings.

    A marker comment stays with the part beside it and does not count as a change.
    """
    found: dict[str, Section] = {}
    ahead = ""
    for index, part in enumerate(_HEADING_RE.split(text)):
        said = _MARKER_RE.sub("", part).strip()
        if not said:
            ahead += part
            continue
        name = f"{key} {said.splitlines()[0]}" if said.startswith("## ") else key
        if name in found:
            name = f"{name} {index}"
        found[name] = Section(name, (ahead + part).strip(), same_as=said)
        ahead = ""
    return list(found.values())
