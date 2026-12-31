"""What the agent reads on its screen, and the text it types."""

import argparse
import json
import os
import sys
import time
from typing import Any

from kohakuterrarium.link.client.server import LinkError
from kohakuterrarium.link.client.texts import as_typed


def line_of(message: dict[str, Any], me: str) -> str:
    """One message as the agent reads it."""
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(message["ts"]))
    if message["channel"]:
        head = f"#{message['channel']} {message['from']}{_reference(message, me)}"
    else:
        to = "you" if message["to"] == me else message["to"]
        head = f"{message['from']} -> {to}"
    # Indented, so that no message can pass for the next one.
    said = "\n".join(filter(None, [_with_files(message), message.get("note")]))
    text = said.replace("\n", "\n    ")
    return f"[{when}] {head}: {text}"


def _with_files(message: dict[str, Any]) -> str:
    """The text, and how the agent gets the files that it cannot open at their place."""
    files = message.get("files") or []
    if not files:
        return message["text"]
    lines, away = message["text"].split("\n"), []
    for file in files:
        if not os.path.isfile(file["path"]):
            away.append(file["id"])
            place, there = (
                f"Path: {file['path']}",
                f"On the computer of KT: {file['id']}",
            )
            lines = [there if line == place else line for line in lines]
    why = (
        "To bring them to your computer"
        if away
        else "Where you may not open that place"
    )
    ids = " ".join(away or [file["id"] for file in files])
    return "\n".join([*lines, as_typed(f"{why}: kt-link get {ids}")])


def _reference(message: dict[str, Any], me: str) -> str:
    """The short id of a channel message, and the start of the one it answers."""
    shown = f" #{message['ref']}" if message.get("ref") else ""
    if quote := message.get("quote"):
        whose = "you" if quote["sender"] == me else quote["sender"]
        shown += f' (in reply to {whose}: "{quote["text"]}")'
    return shown


def show_messages(messages: list[dict], me: str, as_json: bool) -> None:
    for message in messages:
        print(json.dumps(message) if as_json else line_of(message, me))
    sys.stdout.flush()


def remark(text: str, program: str = "") -> None:
    # An agent reads both streams as one, so the result has to come first.
    sys.stdout.flush()
    print(as_typed(text, program), file=sys.stderr, flush=True)


def add_note(text: str, as_json: bool = False) -> None:
    """Say more about a result, below it; JSON for a program stays alone on its stream."""
    # An agent may get two streams in any order, so both stand on one.
    if as_json:
        remark(text)
    else:
        print(as_typed(text), flush=True)


def text_of(args: argparse.Namespace, missing: str = "") -> str:
    """The text of a command; without one it is refused with the words ``missing``."""
    text = args.text or ""
    # An agent's shell may be a terminal, where nobody types anything.
    if text == "-" or (args.text is None and not sys.stdin.isatty()):
        text = sys.stdin.buffer.read().decode("utf-8")
    if missing and not text.strip():
        raise LinkError(missing)
    return text
