"""What the ``kt`` commands say, in the language of the user.

A sentence is written in English where it is said, and that sentence is its key in a
table. One without a translation is said in English.
"""

import kohakuterrarium.hosting.installs.words as installs_words
from kohakuterrarium.builtins.command_words import standing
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
    pictures,
    reasons,
    run,
    session,
    settings,
    uninstall,
    voice,
)
from kohakuterrarium.cli.words.help import admin as admin_help
from kohakuterrarium.cli.words.help import commands, daily, gem, running, server, tools
from kohakuterrarium.cli.words.serving import (
    join,
    link,
    machine,
    mcp_serve,
    serve,
    service,
    tunnel,
    worker,
)
from kohakuterrarium.core.config.words import told
from kohakuterrarium.hosting import stopped_words
from kohakuterrarium.hypha import words as place_words
from kohakuterrarium.llm.discovery import words as discovery_words
from kohakuterrarium.machines.by_ssh import words as ssh_words
from kohakuterrarium.packages.installed import newer_words
from kohakuterrarium.packages.installed.at_fault import with_package
from kohakuterrarium.session.machines import words as machine_words
from kohakuterrarium.session.occupancy import open_words
from kohakuterrarium.session.repair import words as damage
from kohakuterrarium.studio.usage import words as usage_words
from kohakuterrarium.terminal.select import words as choice
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.wording.sentences import LANGUAGES, Table, speaker

said_reason = deferred("kohakuterrarium.builtins.command_words.turn_error:said_reason")
explained_text = deferred("kohakuterrarium.utils.install.trouble:explained_text")

HELP: Table = (
    admin_help.WORDS
    | commands.WORDS
    | daily.WORDS
    | gem.WORDS
    | machine.HELP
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
    | join.WORDS
    | keys.WORDS
    | link.WORDS
    | machine.WORDS
    | machine_words.WORDS
    | mcp_serve.WORDS
    | models.WORDS
    | newer_words.WORDS
    | outlets.WORDS
    | packages.WORDS
    | pictures.WORDS
    | place_words.WORDS
    | voice.WORDS
    | reasons.WORDS
    | run.WORDS
    | serve.WORDS
    | service.WORDS
    | session.WORDS
    | settings.WORDS
    | standing.WORDS
    | stopped_words.WORDS
    | tunnel.WORDS
    | uninstall.WORDS
    | ssh_words.WORDS
    | usage_words.WORDS
    | worker.WORDS
)
say = speaker(WORDS)
_REASONS: Table = (
    damage.WORDS
    | errors.WORDS
    | join.WORDS
    | mcp_serve.WORDS
    | packages.WORDS
    | pictures.WORDS
    | place_words.WORDS
    | voice.WORDS
    | reasons.WORDS
    | run.WORDS
    | session.WORDS
    | settings.WORDS
    | ssh_words.WORDS
    | worker.WORDS
)


def reason(error: object) -> str:
    """Why a command did not work, in the language of the user where a table has it,
    and the package whose code raised it."""
    raised = error
    if isinstance(error, ImportError) and (said := explained_text(error)):
        return said
    if isinstance(error, OSError):
        error = computer_refusal(error) or error
    text = str(error)
    if said := open_words.translated(text) or discovery_words.translated(text):
        return said
    said = told(text, _REASONS, say)
    said = said_reason(said) if said == text else said
    return with_package(raised, said) if isinstance(raised, BaseException) else said


__all__ = ["HELP", "LANGUAGES", "WORDS", "reason", "say", "speaker", "told"]
