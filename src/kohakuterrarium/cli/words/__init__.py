"""What the ``kt`` commands say, in the language of the user.

A sentence is written in English where it is said, and that sentence is its key in a
table. One without a translation is said in English.
"""

from collections.abc import Callable

import kohakuterrarium.cli.installs_words as installs_words
from kohakuterrarium.builtins.command_words import standing
from kohakuterrarium.cli.select import words as choice
from kohakuterrarium.cli.words import (
    admin,
    audit,
    check,
    drive,
    errors,
    history,
    keys,
    models,
    outlets,
    packages,
    reasons,
    run,
    session,
    settings,
    uninstall,
)
from kohakuterrarium.cli.words.help import admin as admin_help
from kohakuterrarium.cli.words.help import commands, daily, gem, running, server, tools
from kohakuterrarium.cli.words.serving import link, mcp_serve, serve, service, tunnel
from kohakuterrarium.core.config import words as config_words
from kohakuterrarium.llm import discovery_words
from kohakuterrarium.packages.installed import newer_words
from kohakuterrarium.packages.installed.at_fault import with_package
from kohakuterrarium.session import open_words
from kohakuterrarium.session.machines import words as machine_words
from kohakuterrarium.session.repair import words as damage
from kohakuterrarium.studio.usage import words as usage_words
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.sentences import LANGUAGES, Table, speaker
from kohakuterrarium.utils.template import values_of

said_reason = deferred("kohakuterrarium.builtins.command_words.turn_error:said_reason")


def told(reason: str, known: Table, say: Callable[..., str]) -> str:
    """A finished English sentence in the language of the user.

    It is looked up in ``known``, then among what can be wrong with a config file.
    """
    for sentence in sorted(known, key=len, reverse=True):
        if (values := values_of(sentence, reason)) is not None:
            return say(sentence, **values)
    return config_words.translated(reason)


HELP: Table = (
    admin_help.WORDS
    | commands.WORDS
    | daily.WORDS
    | gem.WORDS
    | running.WORDS
    | server.WORDS
    | tools.WORDS
)
WORDS: Table = (
    HELP
    | admin.WORDS
    | audit.WORDS
    | check.WORDS
    | choice.WORDS
    | damage.WORDS
    | drive.WORDS
    | errors.WORDS
    | history.WORDS
    | installs_words.WORDS
    | keys.WORDS
    | link.WORDS
    | machine_words.WORDS
    | mcp_serve.WORDS
    | models.WORDS
    | newer_words.WORDS
    | outlets.WORDS
    | packages.WORDS
    | reasons.WORDS
    | run.WORDS
    | serve.WORDS
    | service.WORDS
    | session.WORDS
    | settings.WORDS
    | standing.WORDS
    | tunnel.WORDS
    | uninstall.WORDS
    | usage_words.WORDS
)
say = speaker(WORDS)
_REASONS: Table = (
    damage.WORDS
    | errors.WORDS
    | mcp_serve.WORDS
    | packages.WORDS
    | reasons.WORDS
    | run.WORDS
    | session.WORDS
    | settings.WORDS
)


def reason(error: object) -> str:
    """Why a command did not work, in the language of the user where a table has it,
    and the package whose code raised it."""
    raised = error
    if isinstance(error, OSError):
        error = computer_refusal(error) or error
    text = str(error)
    if said := open_words.translated(text) or discovery_words.translated(text):
        return said
    said = told(text, _REASONS, say)
    said = said_reason(said) if said == text else said
    return with_package(raised, said) if isinstance(raised, BaseException) else said


__all__ = ["HELP", "LANGUAGES", "WORDS", "reason", "say", "speaker", "told"]
