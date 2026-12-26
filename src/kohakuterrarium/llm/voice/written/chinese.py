"""Chinese in the characters of the page, whichever a model writes.

The models write Simplified and Traditional as it happens, also side by side. Only the
characters change, never the words.
"""

import re
from functools import lru_cache
from pathlib import Path

_FILE = Path(__file__).with_name("characters.txt")
_TRADITIONAL = ("zh-tw", "zh-hant", "zh-hk", "zh-mo")
_HAN = r"\u3400-\u9fff"
_JOINT = re.compile(rf"(?<=[{_HAN}])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[{_HAN}])")
_HALF = re.compile(
    rf"(?<=[{_HAN}])[,?!;:](?=[{_HAN}]|$)|(?<=[A-Za-z0-9])[,?!;](?=[{_HAN}])"
)
_FULL = {",": "，", "?": "？", "!": "！", ";": "；", ":": "："}
_CLAUSE = re.compile(r"[^，。！？；：、,.!?;:\n]+")


class _Table:
    """The characters and phrases of one direction."""

    def __init__(self, pairs: dict[str, str]) -> None:
        self.single = {k: v for k, v in pairs.items() if len(k) == 1}
        self.phrases = {k: v for k, v in pairs.items() if len(k) > 1}
        self.longest = max(map(len, self.phrases), default=1)

    def change(self, text: str) -> str:
        out, at = [], 0
        while at < len(text):
            most = min(self.longest, len(text) - at)
            size = next(
                (n for n in range(most, 1, -1) if text[at : at + n] in self.phrases), 1
            )
            found = text[at : at + size]
            out.append(self.phrases.get(found) or self.single.get(found, found))
            at += size
        return "".join(out)


@lru_cache(maxsize=1)
def _tables() -> dict[str, _Table]:
    parts: dict[str, dict[str, str]] = {}
    for line in _FILE.read_text("utf-8").splitlines():
        if line.startswith("["):
            part = parts.setdefault(line.strip("[]"), {})
        elif "\t" in line:
            one, _, other = line.partition("\t")
            part[one] = other
    return {name: _Table(pairs) for name, pairs in parts.items()}


@lru_cache(maxsize=2)
def _only(name: str) -> frozenset[str]:
    """The characters that the script ``name`` does not have, so that they give the
    other one away."""
    tables = _tables()
    other = next(table for key, table in tables.items() if key != name)
    own = set(other.single) | set(tables[name].single.values())
    # Taiwan has 么 in no word of today.
    return frozenset(set(tables[name].single) - own | {"么"} & set(tables[name].single))


def in_script_of(text: str, language: str) -> str:
    """``text`` in the characters and marks of ``language``; as it is for any that is not
    Chinese.

    A clause that holds no character of the other script is left alone: 后 or 里 may be
    meant.
    """
    language = language.lower()
    if not language.startswith("zh"):
        return text
    name = "traditional" if language.startswith(_TRADITIONAL) else "simplified"
    table, foreign = _tables()[name], _only(name)

    def change(clause: re.Match[str]) -> str:
        said = clause[0]
        return said if foreign.isdisjoint(said) else table.change(said)

    return _HALF.sub(lambda mark: _FULL[mark[0]], _CLAUSE.sub(change, text))


def with_gaps(text: str) -> str:
    """``text`` with a space between Chinese and Latin letters, which models set or
    leave out as it happens."""
    return _JOINT.sub(" ", text)


__all__ = ["in_script_of", "with_gaps"]
