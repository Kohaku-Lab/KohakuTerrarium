"""The line of a note that a session has about itself."""

from collections.abc import Iterator, Mapping
from typing import Any

from kohakuterrarium.builtins.command_words.turn_error import said_service_error
from kohakuterrarium.builtins.ktui.words import many, say
from kohakuterrarium.session.file_note import (
    ANSWER_AGAIN,
    CUT_OFF,
    PICTURE_LEFT_OUT,
    away_times,
    other_branch,
    part_named,
)
from kohakuterrarium.utils.language import system_language

_QUIET = (CUT_OFF, PICTURE_LEFT_OUT)
ENTRIES = ("{n} entry of the history", "{n} entries of the history")
OTHERS = ("{n} other record", "{n} other records")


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
SOUND_LEFT_OUT = "{service} refused the sound, so the work goes on without it."
ALONE = (
    "{machine} went on by itself from {since} to {until}: {n} message.",
    "{machine} went on by itself from {since} to {until}: {n} messages.",
)

LITTLE_ROOM = "{program} gives {model} only {room} tokens of context. KT leaves out what does not fit, so the creature knows less at a time. This gives it more: {setting}"
LESS_ROOM = "{program} gives {model} only {room} of the {most} tokens of context it can have. KT leaves out what does not fit, so the creature knows less at a time. This gives it more: {setting}"
AS_TEXT = "{model} takes no tool calls where it runs, so KT has it write them as text. That works less well than with a model that takes them."

REQUEST_CUT = "The last request was about {size} tokens, and {program} gives {model} only {room}. It leaves out the rest without saying so, so the model has not read everything. A long text is better kept in a file, which the creature reads in parts."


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


def _left_out(note: Mapping[str, Any]) -> Iterator[str]:
    service, reason = note["service"], note.get("said")
    if note.get("sound"):
        yield say(SOUND_LEFT_OUT, service=service)
    elif note.get("side"):
        yield many(note["count"], *LEFT_OUT_SIDE, service=service)
    elif agent := note.get("subagent"):
        yield many(note["count"], *LEFT_OUT_BY, service=service, agent=agent)
    else:
        yield many(note["count"], *LEFT_OUT, service=service)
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
        case "cut_off":
            said = [say("This turn was cut off before it was done.")]
        case "new_conversation" if note.get("elsewhere"):
            said = [
                say(
                    "The former conversation of this creature is on another machine, so "
                    "it began a new one here. It does not know what was said before."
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
            said = [
                say(
                    "This session could not be saved: {error}. KT keeps trying by "
                    "itself. If the session or KT is closed before that works, the "
                    "latest messages are kept in another folder if there is room, and "
                    "are back when KT opens the session again.",
                    error=(note.get("said") or {}).get(system_language())
                    or note.get("error")
                    or "",
                )
            ]
        case "folder_gone":
            said = [
                say(
                    "The working folder {folder} is not there. What this creature does "
                    "with files or commands fails until it is back or another is chosen.",
                    folder=note["folder"],
                )
            ]
        case "picture_left_out":
            said = [" ".join(_left_out(note))]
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
        case "calls_as_text":
            said = [say(AS_TEXT, model=note["model"])]
        case "key_missing":
            said = [_without_key(note)]
        case "plugin_failed":
            line = "The plugin “{plugin}” failed in {hook}, so it did nothing there."
            plugin = part_named(note, hook=False)
            said = [say(line, plugin=plugin, hook=note["hook"]), note["error"]]
        case "call_unchecked":
            line = "The plugin “{plugin}” failed, so this call of {tool} went on without its check."
            plugin = part_named(note, hook=False)
            said = [say(line, plugin=plugin, tool=note["tool"]), note["error"]]
        case "held_up":
            line = (
                "“{part}” held up everything else in KT for {seconds} s within a minute. "
                "Its author can change that: long work belongs behind `await`."
            )
            said = [say(line, part=part_named(note), seconds=note["seconds"])]
        case "output_failed":
            line = "The output “{part}” failed, so something is missing there."
            said = [say(line, part=part_named(note)), note["error"]]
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
