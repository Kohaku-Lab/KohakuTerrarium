"""The line of a note that a session has about itself."""

from collections.abc import Iterator, Mapping
from typing import Any

from kohakuterrarium.builtins.command_words.turn_error import said_service_error
from kohakuterrarium.builtins.plain_words import many, say
from kohakuterrarium.core.config.words import translated
from kohakuterrarium.core.conversation.file_note import (
    ANSWER_AGAIN,
    CUT_OFF,
    FACTS,
    FIRST_KEY,
    KEY_CHANGED,
    PICTURE_LEFT_OUT,
    away_times,
    key_change_parts,
    other_branch,
    part_named,
)
from kohakuterrarium.utils.wording.language import system_language

_QUIET = (CUT_OFF, KEY_CHANGED, PICTURE_LEFT_OUT)
ENTRIES = ("{n} entry of the history", "{n} entries of the history")
OTHERS = ("{n} other record", "{n} other records")


LIMIT_SHARED = (
    "The money limit of ${limit} that {name} and the creatures below it share is reached. "
    "This creature goes on once you allow {name} more."
)

GIVE_PRICE = (
    "You can give it in Settings → Models, under Price; from then on it counts."
)
# By why it is not counted, and whether the model is named.
MONEY = {
    ("price", True): (
        "KT does not know the price of {model}, so what it costs is not counted for the "
        "money limit."
    ),
    ("price", False): (
        "A sub-agent or a compaction used a model whose price KT does not know. What that costs is not "
        "counted for the money limit."
    ),
    ("subscription", True): (
        "Your subscription pays for {model}, so nothing of it is counted for the money "
        "limit."
    ),
    ("subscription", False): (
        "A sub-agent or a compaction used a model that your subscription pays for. Nothing of that is "
        "counted for the money limit."
    ),
}
LEFT_OUT = (
    "{service} refused {n} picture, so the creature goes on without it.",
    "{service} refused {n} pictures, so the creature goes on without them.",
)
LEFT_OUT_BY = (
    "{service} refused {n} picture, so the sub-agent {agent} goes on without it.",
    "{service} refused {n} pictures, so the sub-agent {agent} goes on without them.",
)
LEFT_OUT_SIDE = (
    "{service} refused {n} picture, so the side question goes on without it.",
    "{service} refused {n} pictures, so the side question goes on without them.",
)
NOT_PLAYED = (
    "{service} refused {n} recording, so the creature goes on without it.",
    "{service} refused {n} recordings, so the creature goes on without them.",
)
NOT_PLAYED_BY = (
    "{service} refused {n} recording, so the sub-agent {agent} goes on without it.",
    "{service} refused {n} recordings, so the sub-agent {agent} goes on without them.",
)
NOT_PLAYED_SIDE = (
    "{service} refused {n} recording, so the side question goes on without it.",
    "{service} refused {n} recordings, so the side question goes on without them.",
)
ALONE = (
    "{machine} went on by itself from {since} to {until}: {n} message.",
    "{machine} went on by itself from {since} to {until}: {n} messages.",
)

NOT_OPENED = "The creature did not get to hear or see {names}: the computer it runs on has nothing that opens it."
NOT_OPENED_BY = "The sub-agent {agent} did not get to hear or see {names}: the computer it runs on has nothing that opens it."

NOT_KNOWN = "Not in this branch: {names}. They were in the team at that moment, but the first session does not know how they were set up."
LEFT_SOMETIME = "Not in this branch: {names}. They left the team, and the first session does not know when."
FILES_GONE = (
    "Not in this branch: what the team had on {machines}. The files of that are gone."
)

LITTLE_ROOM = "{program} gives {model} only {room} tokens of context. KT leaves out what does not fit, so the creature knows less at a time. This gives it more: {setting}"
LESS_ROOM = "{program} gives {model} only {room} of the {most} tokens of context it can have. KT leaves out what does not fit, so the creature knows less at a time. This gives it more: {setting}"
AS_TEXT = "{model} takes no tool calls where it runs, so KT has it write them as text. That works less well than with a model that takes them."

GUARD_FAILED = "The plugin “{plugin}” failed, so calls are refused until it works again or is switched off."

REQUEST_CUT = "The last request was about {size} tokens, and {program} gives {model} only {room}. It leaves out the rest without saying so, so the model has not read everything."
LONG_MESSAGE = "This message is about {size} tokens, too much at once for the {room} tokens of context that {model} has. The creature gets its beginning, its end and the place of a file with all of it, which it can read in parts."


def _why(note: Mapping[str, Any]) -> str:
    return translated(str(note["error"]))


def _away(note: Mapping[str, Any]) -> Iterator[str]:
    since, until = away_times(note)
    yield many(
        note["messages"], *ALONE, machine=note["machine"], since=since, until=until
    )
    if (other := other_branch(note)) is not None:
        command, away = other
        words = "Shown with {command}." if away else "Back with {command}."
        yield say(words, command=command)


def _answering(note: Mapping[str, Any]) -> Iterator[str]:
    yield say(
        "{machine} was answering this when it went out of reach.",
        machine=note["machine"],
    )
    if note.get("waits"):
        yield say("If it finishes, the answer comes when it is back.")
    yield say("{command} answers again here.", command=ANSWER_AGAIN)


def _little_room(note: Mapping[str, Any]) -> str:
    sizes = {"room": f"{note['room']:,}", "most": f"{note['most']:,}"}
    named = {key: note[key] for key in ("program", "model", "setting")}
    return say(LESS_ROOM if note["most"] else LITTLE_ROOM, **named, **sizes)


def _not_opened(note: Mapping[str, Any]) -> Iterator[str]:
    names = ", ".join(note["names"])
    agent = note.get("subagent")
    yield say(NOT_OPENED_BY if agent else NOT_OPENED, names=names, agent=agent)
    if size := note.get("size_mb"):
        yield say("alt+g downloads it ({size} MB).", size=size)
    else:
        yield say("WAV and MP3 are played, and everything where ffmpeg is on the PATH.")


def _without_key(note: dict) -> str:
    """The line about a secret that is not here, with where to give it."""
    if note.get("options"):
        return say(
            "This creature works without {key}, which is not on the computer it runs on: "
            "give it again in the options of “{options}”.",
            key=note["key"],
            options=note["options"],
        )
    if note.get("file"):
        return say(
            "This creature works without {key}, which is not on the computer it runs on: "
            "write it into {file}, then open the session again.",
            key=note["key"],
            file=note["file"],
        )
    return say(
        "This creature works without {key}, which is not on the computer it runs on: "
        "give it there with “{command}”, then open the session again.",
        key=note["key"],
        command=note["command"],
    )


def _not_saved(note: Mapping[str, Any]) -> str:
    """That a session waits to be saved; ``machine`` is the other one that keeps its file."""
    error = (note.get("said") or {}).get(system_language()) or note.get("error") or ""
    if machine := note.get("machine"):
        return say(
            "This session could not be saved on {machine}: {error}. KT keeps trying by "
            "itself. Remove the cause on {machine}; if KT is closed there before that "
            "works, the latest messages are kept in another folder of {machine} if there "
            "is room, and are back when KT opens the session again.",
            error=error,
            machine=machine,
        )
    return say(
        "This session could not be saved: {error}. KT keeps trying by itself. If the "
        "session or KT is closed before that works, the latest messages are kept in "
        "another folder if there is room, and are back when KT opens the session again.",
        error=error,
    )


def _not_in_branch(note: Mapping[str, Any]) -> Iterator[str]:
    if were := note.get("were"):
        yield say(NOT_KNOWN, names=", ".join(were))
    if maybe := note.get("maybe"):
        yield say(LEFT_SOMETIME, names=", ".join(maybe))
    if machines := note.get("machines"):
        yield say(FILES_GONE, machines=", ".join(machines))


def _left_out(note: Mapping[str, Any]) -> Iterator[str]:
    service, reason = note["service"], note.get("said")
    played = note.get("recording")
    if note.get("side"):
        words = NOT_PLAYED_SIDE if played else LEFT_OUT_SIDE
    elif note.get("subagent"):
        words = NOT_PLAYED_BY if played else LEFT_OUT_BY
    else:
        words = NOT_PLAYED if played else LEFT_OUT
    agent = note.get("subagent") or ""
    yield many(note["count"], *words, service=service, agent=agent)
    if reason:
        yield say("{service} said: {said}", service=service, said=reason)


def file_note_line(note: Mapping[str, Any]) -> str:
    """What a ``file_note`` says, as the web page says it."""
    match note.get("kind"):
        case "went_on":
            said = [
                say(
                    "An older version of KT went on in the old file of this session. "
                    "That part is now the session “{session}”.",
                    session=note.get("session") or "",
                )
            ]
        case "away":
            said = [" ".join(_away(note))]
        case "answering":
            said = [" ".join(_answering(note))]
        case "goes_on_here":
            said = [
                say(
                    "This session was on {machine} and goes on here now. What is still "
                    "done on {machine} comes in as a branch once it is connected again. "
                    "To work with it on {machine}, open it in the app or on the page of "
                    "KT.",
                    machine=note["machine"],
                )
            ]
        case "damaged" if note.get("from_old"):
            said = [
                say(
                    "The file of this session was damaged. "
                    "What could still be read, and what the older file has, is here."
                )
            ]
        case "damaged":
            said = [
                say(
                    "The file of this session was damaged. "
                    "Everything that could still be read is here."
                )
            ]
        case "began_as_bud":
            said = [
                say(
                    "From here on this is a bud of {of}. What is above was said with {of}.",
                    of=note["of"],
                )
            ]
            if note.get("folder"):
                said.append(
                    say(
                        "It works in {folder}, on the branch {branch}.",
                        folder=note["folder"],
                        branch=note["branch"],
                    )
                )
        case "cut_off":
            said = [say("This turn was cut off before it was done.")]
        case "new_conversation" if note.get("elsewhere"):
            said = [
                say(
                    "The former conversation of this creature is on another machine, so "
                    "it began a new one here. It does not know what was said before."
                )
            ]
        case "new_conversation" if note.get("told") and note["cut"]:
            said = [
                say(
                    "The program that runs this creature could not copy its "
                    "conversation up to here, so it began a new one. It was given "
                    "what was said before as text, without what its tools returned, "
                    "and without the beginning, which was too long."
                )
            ]
        case "new_conversation" if note.get("told"):
            said = [
                say(
                    "The program that runs this creature could not copy its "
                    "conversation up to here, so it began a new one. It was given "
                    "what was said before as text, without what its tools returned."
                )
            ]
        case "new_conversation":
            said = [
                say(
                    "This creature could not go on with its former conversation, so it "
                    "began a new one. It does not know what was said before."
                )
            ]
        case "not_saved":
            said = [_not_saved(note)]
        case "not_in_branch":
            said = [*_not_in_branch(note)]
        case "folder_gone":
            said = [
                say(
                    "The working folder {folder} is not there. What this creature does "
                    "with files or commands fails until it is back or another is chosen.",
                    folder=note["folder"],
                )
            ]
        case "model_gone":
            line = "{model}, the model of this creature, cannot be used."
            on = (
                "It goes on with {model}."
                if note.get("now")
                else "Choose another one for it."
            )
            said = [
                say(line, model=note["model"]),
                _why(note),
                say(on, model=note.get("now")),
            ]
        case "picture_left_out":
            said = [" ".join(_left_out(note))]
        case "key_changed":
            said = [
                " ".join(
                    say(line, **values)
                    for line, values in key_change_parts(note, say(FIRST_KEY))
                )
            ]
        case "needs_converter":
            said = [" ".join(_not_opened(note))]
        case "mcp_missing":
            line = "This creature works without the MCP server “{server}”."
            said = [
                say(line, server=note["server"]),
                said_service_error(note["error"]),
            ]
        case "little_room":
            said = [_little_room(note)]
        case "request_cut":
            sizes = {key: f"{note[key]:,}" for key in ("size", "room")}
            named = {key: note[key] for key in ("program", "model")}
            said = [say(REQUEST_CUT, **named, **sizes)]
        case "long_message":
            sizes = {key: f"{note[key]:,}" for key in ("size", "room")}
            said = [say(LONG_MESSAGE, model=note["model"], **sizes)]
        case "calls_as_text":
            said = [say(AS_TEXT, model=note["model"])]
        case "key_missing":
            said = [_without_key(note)]
        case "limit_above":
            said = [say(LIMIT_SHARED, name=note["name"], limit=note["limit"])]
        case "money_not_counted":
            line = MONEY[note["why"], bool(note.get("model"))]
            said = [say(line, model=note.get("model", ""))]
            if note["why"] == "price":
                said.append(say(GIVE_PRICE))
        case "plugin_failed":
            line = "The plugin “{plugin}” failed in {hook}, so it did nothing there."
            plugin = part_named(note, hook=False)
            said = [say(line, plugin=plugin, hook=note["hook"]), _why(note)]
        case "call_unchecked":
            line = "The plugin “{plugin}” failed, so this call of {tool} went on without its check."
            plugin = part_named(note, hook=False)
            said = [say(line, plugin=plugin, tool=note["tool"]), _why(note)]
        case "guard_failed":
            said = [
                say(GUARD_FAILED, plugin=part_named(note, hook=False)),
                _why(note),
            ]
        case "held_up":
            line = (
                "“{part}” held up everything else in KT for {seconds} s within a minute. "
                "Its author can change that: long work belongs behind `await`."
            )
            said = [say(line, part=part_named(note), seconds=note["seconds"])]
        case "output_failed":
            line = "The output “{part}” failed, so something is missing there."
            said = [say(line, part=part_named(note)), _why(note)]
        case "facts_missing":
            missing = "; ".join(say(FACTS[one]) for one in note["missing"])
            line = (
                "This session was joined or split, and KT could not write into its new "
                "file: {missing}. The conversation is all here."
            )
            said = [say(line, missing=missing), _why(note)]
        case "text_repeated":
            line = (
                "The plugin “{part}” gives the model the same text again with every "
                "request, which costs more each time."
            )
            said = [say(line, part=part_named(note))]
        case _:
            parts = [
                many(note[key], *words)
                for key, words in (("entries", ENTRIES), ("others", OTHERS))
                if note.get(key)
            ]
            if note.get("conversation"):
                parts.append(
                    say("the saved conversation, put together again from the history")
                )
            said = [say("Part of this session could not be read:")]
            said += [f"· {part}" for part in parts]
    if note.get("file"):
        said.append(say("Untouched file: {file}", file=note["file"]))
    return "\n".join(said)


def note_tone(note: Mapping[str, Any]) -> str:
    """How loud the line of a ``file_note`` is."""
    return "muted" if note.get("kind") in _QUIET else "attention"
