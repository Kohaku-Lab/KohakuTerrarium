"""Lines in a session about its file, a turn that broke off, or a machine that was away.

A note is an event of type ``file_note`` in the log of one creature. Every view of
the history shows it as a line; the model never reads it.
"""

from collections.abc import Iterator, Mapping
from datetime import datetime
from typing import Any

FILE_NOTE = "file_note"
# Part of the file could not be read: ``entries`` of the log, the ``conversation``,
# ``others`` such as settings or messages of a channel.
UNREADABLE = "unreadable"
# An older version of KT went on in the old file; that is the session ``session``.
WENT_ON = "went_on"
# The whole file was damaged and was made anew, ``from_old`` with the older file.
DAMAGED = "damaged"
# Writing to the file failed with ``error`` while the session ran.
NOT_SAVED = "not_saved"
# The process ended in the middle of the turn above.
CUT_OFF = "cut_off"
# The machine ``machine`` went on alone from ``since`` to ``until``: ``messages``. Theirs is
# the branch ``there`` of the turn ``turn`` up to ``last``, a turn and its branch. ``here`` is
# the branch of ``turn`` that went on here, None when nothing did.
AWAY = "away"
# ``machine`` was answering the message of ``turn`` on ``branch`` when the session went on
# elsewhere; ``waits`` while its answer may still come.
ANSWERING = "answering"

# The session was on ``machine``; a terminal, which does not reach that, goes on with it.
GOES_ON_HERE = "goes_on_here"

# The program behind a creature began a new conversation with the turn above: its former one
# is on another machine (``elsewhere``) or could not be gone on with.
NEW_CONVERSATION = "new_conversation"

# ``count`` pictures, or sounds and videos (``recording``), were left out of what the model gets: ``service`` refused them and
# ``said`` why. The model is that of the creature, or of its sub-agent ``subagent``;
# ``side`` when that answers a side question.
PICTURE_LEFT_OUT = "picture_left_out"

# ``service`` refused a key, so the creature, or its sub-agent ``subagent``, goes on with
# the one called ``key``. ``passed`` are those that come before it, each with its ``name``
# and ``why``: "limited", "spent", "wrong", or "gone" for a chosen one that is no longer
# there; ``until`` when the service said it. A key without a name is the first one ever.
KEY_CHANGED = "key_changed"

# The sounds and videos ``names`` were not played, since the machine of the creature has
# nothing that opens them; what does has ``size_mb``, 0 where there is none to download.
# ``turn`` is the turn that did without, ``subagent`` who did when it was a sub-agent.
NEEDS_CONVERTER = "needs_converter"

# The creature works without the MCP server ``server``: ``error`` says why.
MCP_MISSING = "mcp_missing"

# The secret ``key`` of a saved session is not on the computer of the creature. It can be
# written into the config ``file``, given by ``command``, or in the ``options`` of a tool
# or plugin.
KEY_MISSING = "key_missing"

# The hook ``hook`` of the plugin ``plugin`` failed with ``error`` and did nothing.
PLUGIN_FAILED = "plugin_failed"

# A money limit is set, but tokens are not counted for it: ``why`` is "price" when that of
# ``model`` is not known, "subscription" when one pays; without ``model`` a sub-agent's.
MONEY_NOT_COUNTED = "money_not_counted"

# The turn waits: the creature ``name`` above this one reached its money limit of ``limit``
# dollars, and what this one costs counts for it.
LIMIT_ABOVE = "limit_above"

# The guard ``plugin`` failed with ``error``, so a call of ``tool`` went on unchecked.
CALL_UNCHECKED = "call_unchecked"

# The guard ``plugin`` failed with ``error``, and calls are refused until it works.
GUARD_FAILED = "guard_failed"

# The model ``model`` chosen for the creature cannot be used: ``error`` says why. It goes
# on with ``now``, empty where it has none.
MODEL_GONE = "model_gone"

# What stands over a creature until the user acts: a guard that fails, parts left out of a
# session from elsewhere.
GUARD = "guard"
LEFT_OUT = "left_out"

# The part ``part`` of the package ``package`` had the event loop for ``seconds`` within a
# minute; ``hook`` when it is a plugin. Everything else in the process waited meanwhile.
HELD_UP = "held_up"

# The output ``part`` of the package ``package`` failed with ``error``.
OUTPUT_FAILED = "output_failed"

# The plugin ``part`` of the package ``package`` gives the model one text over and over.
TEXT_REPEATED = "text_repeated"

# The server ``program`` gives ``model`` only ``room`` tokens of context, where it could have
# ``most``, 0 when it does not say. ``setting`` is what gives it more there.
LITTLE_ROOM = "little_room"

# ``model`` takes no tools where it runs, so KT has it write its calls as text.
CALLS_AS_TEXT = "calls_as_text"

# The last request had about ``size`` tokens: more than the ``room`` that ``program`` gives
# ``model``, which leaves out the rest without saying so.
REQUEST_CUT = "request_cut"

# A message had about ``size`` tokens, too many for the ``room`` that ``model`` has. The
# model gets its beginning, its end and the place of a file with all of it.
LONG_MESSAGE = "long_message"

# This session is a fork, and the creatures ``were`` worked in the first one then, though it
# does not know enough of them to have them here. Those in ``maybe`` left it at a time that it
# does not know. What the team had on ``machines`` is gone.
NOT_IN_BRANCH = "not_in_branch"

# Two sessions were joined, or one was split, and the ``missing`` facts of the whole could
# not be written into the new file: ``error`` says why.
FACTS_MISSING = "facts_missing"

# What each missing fact is, by its word in ``missing``.
FACTS = {
    "origin": "which sessions it came from",
    "settings": "how it is opened again",
    "owners": "whose it is",
    "team": "who is in the team",
    "starter": "who started it",
    "trust": "what you allowed in it, so KT may ask again",
}

# The creature is a bud, and went its own way here: what is above was said with ``of``.
# ``folder`` is its own copy of the project, on the Git branch ``branch``.
BEGAN_AS_BUD = "began_as_bud"

# What each start of the creature may tell of again.
AT_EACH_START = frozenset(
    {
        MCP_MISSING,
        KEY_MISSING,
        MODEL_GONE,
        PLUGIN_FAILED,
        GUARD_FAILED,
        LITTLE_ROOM,
        CALLS_AS_TEXT,
        HELD_UP,
        OUTPUT_FAILED,
        TEXT_REPEATED,
    }
)

# The working folder ``folder`` of the creature is not there.
FOLDER_GONE = "folder_gone"

# The command that has the last message answered again.
ANSWER_AGAIN = "/regen"

# Rows after which a question is no longer the last thing said.
_ASKED = frozenset({"user_message", "user_input"})
_SAID = _ASKED | {"processing_start", "context_cleared"}


def notes_at_their_turn(
    events: list[dict], branches: Mapping[int, int] | None = None
) -> list[dict]:
    """Shown ``events`` with each ``away`` note before the turn where the two parted.

    ``branches`` are the shown ones; a note tells of its turn's in ``shown``. A note
    about an open question is left out once something was said after it.
    """
    placed = [event for event in _without_settled(events) if not _is_away(event)]
    for note in filter(_is_away, events):
        turn = note["turn"]
        at = next(
            (i for i, one in enumerate(placed) if (one.get("turn_index") or 0) >= turn),
            len(placed),
        )
        placed.insert(at, note | {"shown": (branches or {}).get(turn)})
    return placed


def _without_settled(events: list[dict]) -> list[dict]:
    told: set[tuple[str | None, ...]] = set()
    kept, asked = [], {
        (event.get("turn_index"), event.get("branch_id"))
        for event in events
        if event.get("type") in _ASKED
    }
    settled = False
    for event in reversed(events):
        if event.get("type") == FILE_NOTE and event.get("kind") == ANSWERING:
            if settled or (event["turn"], event["branch"]) not in asked:
                continue
        if event.get("type") == FILE_NOTE and event.get("kind") in AT_EACH_START:
            keys = ("kind", "server", "key", "plugin", "hook", "part")
            what = tuple(event.get(key) for key in keys)
            if what in told:
                continue
            told.add(what)
        settled = settled or event.get("type") in _SAID or _is_away(event)
        kept.append(event)
    return kept[::-1]


def _is_away(event: Mapping[str, Any]) -> bool:
    return event.get("type") == FILE_NOTE and event.get("kind") == AWAY


def away_times(note: Mapping[str, Any]) -> tuple[str, str]:
    """When a machine went on alone, from and to; with the date unless it was today."""
    day, times = datetime.now().date(), []
    for ts in (note["since"], note["until"]):
        at = datetime.fromtimestamp(ts)
        times.append(at.strftime("%H:%M" if at.date() == day else "%Y-%m-%d %H:%M"))
        day = at.date()
    return times[0], times[1]


def other_branch(note: Mapping[str, Any]) -> tuple[str, bool] | None:
    """What to type for the branch of an ``away`` note that is not shown.

    With whether that is the one of the other machine; None when there is only one.
    """
    if note.get("here") is None:
        return None
    if note.get("shown") == note["there"]:
        return f"/branch {note['turn']} {note['here']}", False
    turn, branch = note["last"]
    return f"/branch {turn} {branch}", True


# What a running session sends once its file takes writes again. It is not recorded.
SAVED_AGAIN = "session_saved"

_OF_A_TURN = frozenset({KEY_CHANGED, PICTURE_LEFT_OUT, NEEDS_CONVERTER})


def is_of_a_turn(activity: str, note: Mapping[str, Any] | None) -> bool:
    """Whether an activity belongs to one version of a turn.

    What is told of the session itself is there for whichever version somebody reads.
    """
    if activity == FILE_NOTE:
        return (note or {}).get("kind") in _OF_A_TURN
    return activity != SAVED_AGAIN


def is_over(event: dict, unsaved_since: float | None) -> bool:
    """Whether an event tells of a write that failed and was made up for. Rows wait for
    the file since ``unsaved_since``; None when all are in it."""
    if event.get("type") != FILE_NOTE or event.get("kind") != NOT_SAVED:
        return False
    return unsaved_since is None or event.get("ts", 0) < unsaved_since


def _where_to_give(note: Mapping[str, Any]) -> str:
    if note.get("options"):
        return f"give it again in the options of {note['options']}"
    way = (
        f"write it into {note['file']}"
        if note.get("file")
        else f'give it with "{note["command"]}"'
    )
    return f"{way}, then open the session again"


def _needs_converter(note: Mapping[str, Any]) -> str:
    names = ", ".join(note["names"])
    who = f"sub-agent {agent}" if (agent := note.get("subagent")) else "creature"
    line = (
        f"The {who} did not get to hear or see {names}: its computer has nothing that "
        "opens, cuts or converts it."
    )
    if note.get("size_mb"):
        return (
            f"{line} KT downloads that for you ({note['size_mb']} MB): in ktui with "
            "alt+g, or on the page in Settings, Computer and browser. An ffmpeg on the PATH does too."
        )
    return (
        f"{line} KT has none for this kind of computer. WAV and MP3 are played as they "
        "are, and everything where ffmpeg is on the PATH."
    )


def _not_in_branch(note: Mapping[str, Any]) -> Iterator[str]:
    if were := note.get("were"):
        yield (
            f"Not in this branch: {', '.join(were)}. They were in the team at that "
            "moment, but the first session does not know how they were set up."
        )
    if maybe := note.get("maybe"):
        yield (
            f"Not in this branch: {', '.join(maybe)}. They left the team, and the first "
            "session does not know when."
        )
    if machines := note.get("machines"):
        yield (
            f"Not in this branch: what the team had on {', '.join(machines)}. The files "
            "of that are gone."
        )


def part_named(note: Mapping[str, Any], *, hook: bool = True) -> str:
    """The part or plugin a note is about, with its hook and its package."""
    name = str(note.get("part") or note.get("plugin") or "")
    if hook and note.get("hook"):
        name = f"{name} · {note['hook']}"
    return f"{name} ({note['package']})" if note.get("package") else name


def began_with_text(note: dict) -> str:
    """The line for a conversation that began anew and was given the former one as text."""
    return (
        "The program that runs this creature could not copy its conversation up to here, "
        "so it began a new one. It was given what was said before as text, without what "
        "its tools returned"
        + (", and without the beginning, which was too long." if note["cut"] else ".")
    )


# How a key is called that has no name of its own.
FIRST_KEY = "Key 1"


def time_of(ts: float) -> str:
    """A time for a line that is read on that day, or with its date."""
    at = datetime.fromtimestamp(ts)
    today = at.date() == datetime.now().date()
    return at.strftime("%H:%M" if today else "%Y-%m-%d %H:%M")


# Why a key was passed over, by the ``why`` of the note.
KEY_PASSED = {
    "limited": "The key “{key}” rests for a moment, because {service} limits it.",
    "limited_until": "{service} limits the key “{key}” until {time}.",
    "spent": "The key “{key}” of {service} has nothing left.",
    "spent_until": "The key “{key}” of {service} has nothing left until {time}.",
    "wrong": "{service} does not accept the key “{key}”.",
    "gone": "The key “{key}” that was chosen for {service} is no longer there.",
}
KEY_NOW = "KT goes on with the key “{key}”."
KEY_NOW_BY = "The sub-agent {agent} goes on with the key “{key}”."


def key_change_parts(
    note: Mapping[str, Any], nameless: str = FIRST_KEY
) -> Iterator[tuple[str, dict[str, str]]]:
    """The sentences of a ``key_changed`` note, each with what stands in it."""
    service = str(note["service"])
    for one in note["passed"]:
        values = {"key": one["name"] or nameless, "service": service}
        until = one.get("until")
        why = f"{one['why']}_until" if until else one["why"]
        yield KEY_PASSED[why], values | ({"time": time_of(until)} if until else {})
    values = {"key": note["key"] or nameless}
    if agent := note.get("subagent"):
        yield KEY_NOW_BY, values | {"agent": str(agent)}
    else:
        yield KEY_NOW, values


def _key_changed(note: Mapping[str, Any]) -> str:
    return " ".join(line.format(**values) for line, values in key_change_parts(note))


def file_note_text(note: dict) -> str:
    """The line of a note, in English."""
    file = str(note.get("file") or "")
    match note.get("kind"):
        case "went_on":
            return (
                "An older version of KT went on in the old file of this session. "
                f'That part is in the session "{note.get("session") or ""}".'
            )
        case "damaged":
            older = " and in the older file" if note.get("from_old") else ""
            return (
                "The file of this session was damaged. What could be read in it"
                f"{older} is here. The damaged file: {file}"
            )
        case "began_as_bud":
            of = note["of"]
            began = (
                f"From here on this is a bud of {of}. What is above was said with {of}."
            )
            if note.get("folder"):
                began += (
                    f" It works in {note['folder']}, on the branch {note['branch']}."
                )
            return began
        case "cut_off":
            return "This turn was cut off before it was done."
        case "new_conversation" if note.get("elsewhere"):
            return (
                "The former conversation of this creature is on another machine, so it "
                "began a new one here. It does not know what was said before."
            )
        case "new_conversation" if note.get("told"):
            return began_with_text(note)
        case "new_conversation":
            return (
                "This creature could not go on with its former conversation, so it began "
                "a new one. It does not know what was said before."
            )
        case "not_saved":
            return (
                f"This session could not be saved: {note.get('error') or ''}. KT keeps "
                "trying by itself. If the session or KT is closed before that works, the latest "
                "messages are kept in another folder if there is room, and are back when "
                "KT opens the session again."
            )
        case "picture_left_out":
            count, said = note["count"], note.get("said")
            kind = "recording" if note.get("recording") else "picture"
            what = f"a {kind}" if count == 1 else f"{count} {kind}s"
            why = f" It said: {said}" if said else ""
            who = (
                f"sub-agent {agent}" if (agent := note.get("subagent")) else "creature"
            )
            who = "side question" if note.get("side") else who
            return (
                f"{note['service']} refused {what}, so the {who} goes on without "
                f"{'it' if count == 1 else 'them'}.{why}"
            )
        case "key_changed":
            return _key_changed(note)
        case "needs_converter":
            return _needs_converter(note)
        case "mcp_missing":
            why = str(note["error"]).partition("\n")[0]
            return f"{note['server']} (MCP) is not there for this creature. {why}"
        case "key_missing":
            return (
                f"This creature works without {note['key']}, which is not on the "
                f"computer it runs on: {_where_to_give(note)}."
            )
        case "model_gone":
            why = str(note["error"]).partition("\n")[0].rstrip(".")
            now = note.get("now")
            on = f"It goes on with {now}." if now else "Choose another one for it."
            return f"{note['model']}, the model of this creature, cannot be used: {why}. {on}"
        case "limit_above":
            return (
                f"The money limit of ${note['limit']} that {note['name']} and the "
                "creatures below it share is reached. This creature goes on once "
                f"{note['name']} is allowed more."
            )
        case "money_not_counted":
            model = note.get("model")
            who = (
                f"What {model} costs"
                if model
                else "What the model of a sub-agent or a compaction costs"
            )
            why = (
                "a subscription pays for it."
                if note["why"] == "subscription"
                else "KT does not know its price. You can give it in Settings → Models, "
                "under Price; from then on it counts."
            )
            return f"{who} is not counted for the money limit: {why}"
        case "plugin_failed":
            why = str(note["error"]).partition("\n")[0]
            return (
                f"The plugin {part_named(note, hook=False)} failed in {note['hook']}, "
                f"so it did nothing there: {why}"
            )
        case "call_unchecked":
            why = str(note["error"]).partition("\n")[0]
            return (
                f"The plugin {part_named(note, hook=False)} failed, so this call of "
                f"{note['tool']} went on without its check: {why}"
            )
        case "guard_failed":
            why = str(note["error"]).partition("\n")[0]
            return (
                f"The plugin {part_named(note, hook=False)} failed, so calls are refused "
                f"until it works again or is switched off: {why}"
            )
        case "held_up":
            return (
                f"{part_named(note)} held up everything else in KT for "
                f"{note['seconds']} s within a minute. Its author can change that: long "
                "work belongs behind `await`."
            )
        case "output_failed":
            why = str(note["error"]).partition("\n")[0]
            return (
                f"The output {part_named(note)} failed, so something is missing "
                f"there: {why}"
            )
        case "text_repeated":
            return (
                f"The plugin {part_named(note)} gives the model the same text again "
                "with every request, which costs more each time."
            )
        case "little_room":
            most = f" of the {note['most']:,} it can have" if note["most"] else ""
            return (
                f"{note['program']} gives {note['model']} only {note['room']:,} tokens "
                f"of context{most}. KT leaves out what does not fit, so the creature "
                f"knows less at a time. This gives it more: {note['setting']}"
            )
        case "calls_as_text":
            return (
                f"{note['model']} takes no tool calls where it runs, so KT has it write "
                "them as text. That works less well than with a model that takes them."
            )
        case "request_cut":
            return (
                f"The last request was about {note['size']:,} tokens, and {note['program']} gives "
                f"{note['model']} only {note['room']:,}. It leaves out the rest without "
                "saying so, so the model has not read everything."
            )
        case "long_message":
            return (
                f"This message is about {note['size']:,} tokens, too much at "
                f"once for the {note['room']:,} tokens of context that {note['model']} has. The "
                "creature gets its beginning, its end and the place of a file with all "
                "of it, which it can read in parts."
            )
        case "not_in_branch":
            return " ".join(_not_in_branch(note))
        case "facts_missing":
            missing = "; ".join(FACTS[one] for one in note["missing"])
            why = str(note["error"]).partition("\n")[0]
            return (
                "This session was joined or split, and KT could not write into its new "
                f"file: {missing}. The conversation is all here. {why}"
            )
        case "folder_gone":
            return (
                f"The working folder {note['folder']} is not there. What this creature "
                "does with files or commands fails until it is back or another is chosen."
            )
        case "away":
            count, (since, until) = note["messages"], away_times(note)
            line = (
                f"{note['machine']} went on by itself from {since} to {until}: "
                f"{count} message{'s' * (count != 1)}."
            )
            if (other := other_branch(note)) is None:
                return line
            return f"{line} {'Shown' if other[1] else 'Back'} with {other[0]}."
        case "goes_on_here":
            machine = note["machine"]
            return (
                f"This session was on {machine} and goes on here now. What is still "
                f"done on {machine} comes in as a branch once it is connected again. To "
                f"work with it on {machine}, open it in the app or on the page of KT."
            )
        case "answering":
            line = f"{note['machine']} was answering this when it went out of reach. "
            if note.get("waits"):
                line += "If it finishes, the answer comes when it is back. "
            return f"{line}{ANSWER_AGAIN} answers again here."
    entries = note.get("entries") or 0
    parts = [f"{entries} entries of the history"] if entries else []
    if note.get("others"):
        parts.append(f"{note['others']} other records")
    if note.get("conversation"):
        parts.append("the saved conversation, put together again from the history")
    line = f"Part of this session could not be read: {', '.join(parts)}."
    return f"{line} The file as it was: {file}" if file else line
