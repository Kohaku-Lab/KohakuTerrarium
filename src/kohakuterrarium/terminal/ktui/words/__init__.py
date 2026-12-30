"""What ktui says, in the user's language.

A sentence is written in English where it is said, and that sentence is its key here. One
that ktui does not have is looked up among the words of the built-in slash commands; without
a translation it stays in English.
"""

from typing import Any

from kohakuterrarium.builtins.command_words import away
from kohakuterrarium.builtins.command_words import standing as standing_words
from kohakuterrarium.builtins.command_words import translations
from kohakuterrarium.terminal.ktui.words import around
from kohakuterrarium.terminal.ktui.words import asked
from kohakuterrarium.terminal.ktui.words import blocks
from kohakuterrarium.terminal.ktui.words import budding
from kohakuterrarium.terminal.ktui.words import changed
from kohakuterrarium.terminal.ktui.words import chat
from kohakuterrarium.terminal.ktui.words import debug
from kohakuterrarium.terminal.ktui.words import dialogs
from kohakuterrarium.terminal.ktui.words import engine
from kohakuterrarium.terminal.ktui.words import gems
from kohakuterrarium.terminal.ktui.words import graph
from kohakuterrarium.terminal.ktui.words import keys
from kohakuterrarium.terminal.ktui.words import providers
from kohakuterrarium.terminal.ktui.words import saving
from kohakuterrarium.terminal.ktui.words import server
from kohakuterrarium.terminal.ktui.words import settings
from kohakuterrarium.terminal.ktui.words import states
from kohakuterrarium.terminal.ktui.words import teaching
from kohakuterrarium.terminal.ktui.words import work
from kohakuterrarium.terminal.ktui.words.joining import afar
from kohakuterrarium.terminal.ktui.words.joining import by_ssh
from kohakuterrarium.terminal.ktui.words.older import drives
from kohakuterrarium.terminal.ktui.words.older import talk
from kohakuterrarium.terminal.ktui.words.older import settings as older_settings
from kohakuterrarium.builtins.plain_words import TABLES as PLAIN
from kohakuterrarium.core.config import words as config_words
from kohakuterrarium.hosting import stopped_words as node_words
from kohakuterrarium.hypha import words as place_words
from kohakuterrarium.llm.discovery import words as discovery_words
from kohakuterrarium.machines.by_ssh import words as ssh_words
from kohakuterrarium.packages.installed import newer_words
from kohakuterrarium.session.repair import words as damage_words
from kohakuterrarium.studio.gems.talk import kinds
from kohakuterrarium.session.occupancy import open_words
from kohakuterrarium.session.machines import words as machine_words
from kohakuterrarium.studio.usage import words as usage_words
from kohakuterrarium.terrarium.service.node import words as unanswered_words
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.template import values_of

# the order of the translations of a sentence
LANGUAGES = ("zh-TW", "zh-CN", "ja", "ko", "de")
TABLES = (
    afar,
    around,
    budding,
    by_ssh,
    gems,
    changed,
    usage_words,
    *PLAIN,
    asked,
    states,
    keys,
    chat,
    dialogs,
    providers,
    graph,
    work,
    teaching,
    debug,
    settings,
    blocks,
    engine,
    saving,
    server,
    talk,
    drives,
    older_settings,
    kinds,
    damage_words,
    node_words,
    unanswered_words,
    away,
    machine_words,
    newer_words,
    standing_words,
    discovery_words,
    place_words,
)
# what the server says by itself
OF_THE_SERVER = (
    *server.ANSWERS,
    *damage_words.WORDS,
    *node_words.WORDS,
    *unanswered_words.WORDS,
    *away.WORDS,
    *place_words.WORDS,
    *ssh_words.WORDS,
)
WORDS: dict[str, tuple[str, ...]] = {
    english: translated
    for table in TABLES
    for english, translated in table.WORDS.items()
}


def say(sentence: str, /, **values: Any) -> str:
    """``sentence`` in the language of the user, filled in with ``values``."""
    language = system_language()
    text = sentence
    if language in LANGUAGES:
        if sentence in WORDS:
            text = WORDS[sentence][LANGUAGES.index(language)]
        else:
            text = translations(sentence).get(language, sentence)
    return text.format(**values) if values else text


def said_by_server(detail: str) -> str:
    """Why the server refused, in the language of the user where that is known."""
    for known in OF_THE_SERVER:
        if (values := values_of(known, detail)) is not None:
            return say(known, **values)
    return (
        open_words.translated(detail)
        or discovery_words.translated(detail)
        or config_words.translated(detail)
    )


def reason_of(error: BaseException) -> str:
    """Why something did not work, in the language of the user where that is known."""
    return said_by_server(str(computer_refusal(error) or error) or type(error).__name__)


def many(n: int, one: str, more: str, /, **values: Any) -> str:
    """``one`` or ``more``, whichever fits the number ``{n}``."""
    return say(one if n == 1 else more, n=n, **values)


__all__ = ["LANGUAGES", "TABLES", "WORDS", "many", "said_by_server", "say"]
