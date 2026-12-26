"""Where each tool of a creature runs that works at another place.

A tool class says it in ``works``: ``there`` runs over there, ``here`` needs no
computer, ``here_with_files`` runs here with files of there, ``off`` is about the
computer KT runs on. One of KT's own always says a word. One from outside that says
none is off unless the user lets the tools of packages run here.
"""

from typing import Any

from kohakuterrarium.utils.loop_steps import is_own, module_of

THERE, HERE, WITH_FILES, OFF = "there", "here", "here_with_files", "off"
WORDS = (THERE, HERE, WITH_FILES, OFF)


def word_of(tool: Any) -> str:
    """The word ``tool`` says itself; empty for one that says none.

    A tool from outside that is built on one of KT's own says nothing by that: its own
    part may need the computer KT runs on.
    """
    word = getattr(tool, "works", "")
    if word not in WORDS:
        return ""
    if is_own(tool) or "works" in vars(tool):
        return word
    says = next((cls for cls in type(tool).__mro__ if "works" in vars(cls)), None)
    is_said = says is not None and not says.__module__.startswith("kohakuterrarium.")
    return word if is_said else ""


def runs(tool: Any, packages_too: bool) -> str:
    """Where ``tool`` runs: one of the first three words, or empty when it is off."""
    word = word_of(tool)
    if word:
        return "" if word == OFF else word
    return HERE if packages_too and not is_own(tool) else ""


def silent(tools: list[Any]) -> list[str]:
    """The names of those from outside that say no word, for the user to decide."""
    return sorted(
        one.tool_name for one in tools if not is_own(one) and not word_of(one)
    )


def package_of(tool: Any) -> str:
    """The package that a tool from outside is written in; empty for KT's own."""
    return "" if is_own(tool) else module_of(tool).partition(".")[0]


__all__ = [
    "HERE",
    "OFF",
    "THERE",
    "WITH_FILES",
    "WORDS",
    "package_of",
    "runs",
    "silent",
    "word_of",
]
