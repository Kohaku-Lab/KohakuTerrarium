"""A question to a creature or to the user, and its answer."""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.link.client.news import next_news
from kohakuterrarium.link.client.printing import remark, text_of
from kohakuterrarium.link.client.seats import Place, my_place
from kohakuterrarium.link.client.server import LinkError
from kohakuterrarium.link.client.texts import NO_TEXT, as_typed
from kohakuterrarium.link.client.waking import how_it_comes, warn_if_deaf

# The files of one question together; KT refuses a request of more than 16 MB.
_SENDS = 10 * 1024 * 1024
_GIT_DIFF = re.compile(r"git diff(?: ([^\s-]\S*))?")
# What `ask user` can say beside the question itself.
_ASKS = ("say", "show", "option", "yes", "then", "undo", "until", "ran", "id", "close")


def ask_cmd(args: argparse.Namespace) -> None:
    said = {name: value for name in _ASKS if (value := getattr(args, name))}
    if args.to.removeprefix("@") == "user":
        _ask_user(args, said)
        return
    if said:
        raise LinkError("Only the user gets a card: kt-link ask user ...")
    place = my_place(args.as_name)
    data = place.load()
    until = time.time() + (100.0 if args.seconds is None else args.seconds)
    sent = place.ask("send", to=args.to, text=text_of(args, NO_TEXT), ask=True)
    if held := sent.get("text"):
        # The machine of the creature is away, so nobody answers soon.
        remark(held)
        until = 0.0
    if not _print_answer(args, place, data, sent["id"], until):
        remark(f"No answer yet. It will come {how_it_comes(place)}.")
        raise SystemExit(3)


def _ask_user(args: argparse.Namespace, said: dict[str, Any]) -> None:
    if not (args.text or args.id or args.close):
        raise LinkError('The question is missing: kt-link ask user "Which colour?"')
    more = said.pop("say", "")
    if more == "-":
        more = sys.stdin.buffer.read().decode("utf-8")
    options = [_option(one) for one in said.pop("option", ())]
    card = {**said, "title": args.text or "", "text": more, "options": options}
    card["show"], too_large = _shown(args.show)
    place = my_place(args.as_name)
    data = place.load()
    sent = place.ask("ask_user", **card)
    asked = sent["id"]
    if sent.get("closed"):
        print(json.dumps(sent) if args.json else f"{asked} is closed.")
        return
    for name in too_large:
        remark(f"{name} is too large to send; the user sees only its name.")
    # Said before the waiting: the shell tool of an agent may cut that short.
    told = (
        f"Asked, id {asked}. An answer after this command comes {how_it_comes(place)}."
    )
    print(json.dumps(sent) if args.json else as_typed(told), flush=True)
    if said_of_it := sent.get("remark"):
        remark(said_of_it)
    if not args.seconds:
        warn_if_deaf(place, args.json)
    elif not _print_answer(args, place, data, asked, time.time() + args.seconds):
        remark("No answer yet; the card stays open.")
        raise SystemExit(3)


def _option(text: str) -> dict[str, str]:
    name, *note = re.split(r": |：", text, maxsplit=1)
    return {"name": name, "note": "".join(note)}


def _shown(words: list[str]) -> tuple[list[Any], list[str]]:
    """What goes along with a question, and the names of the files that do not fit."""
    shown, too_large, left = [], [], _SENDS
    for word in words:
        path = Path(os.path.abspath(word))
        if asked := _GIT_DIFF.fullmatch(word.strip()):
            name, data = _diff(asked[1] or "HEAD")
        elif "://" in word or not path.is_file():
            shown.append(word)
            continue
        else:
            inside = path.is_relative_to(Path.cwd())
            name = path.relative_to(Path.cwd()).as_posix() if inside else str(path)
            data = path.read_bytes() if path.stat().st_size <= left else None
        size = path.stat().st_size if data is None else len(data)
        file: dict[str, Any] = {"name": name, "size": size}
        if data is not None and size <= left:
            left -= size
            file["data"] = base64.b64encode(data).decode("ascii")
        else:
            too_large.append(name)
        shown.append(file)
    return shown, too_large


def _diff(against: str) -> tuple[str, bytes]:
    """The change of this folder since its branch left ``against``, new files too, and a
    name for it."""
    with tempfile.TemporaryDirectory() as folder:
        # The index of the user stays as it is.
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(folder, "index")}

        def git(*words: str) -> bytes:
            done = subprocess.run(["git", *words], env=env, capture_output=True)
            if done.returncode:
                why = done.stderr.decode("utf-8", "replace").strip()
                raise LinkError(f"`git diff` cannot be shown: {why}")
            return done.stdout

        try:
            branch = git("rev-parse", "--abbrev-ref", "HEAD").decode("utf-8").strip()
            start, _, end = against.partition("..")
            between = [start, end.lstrip(".")] if end else [start, "HEAD"]
            since = git("merge-base", *between).decode("ascii").strip()
            if not end:
                git("read-tree", "HEAD")
                git("add", "--intent-to-add", ":/")
            to = between[1:] if end else []
            patch = git("diff", "--no-color", "--no-ext-diff", since, *to)
        except OSError as exc:
            raise LinkError(f"`git diff` cannot be shown: {exc}") from exc
    if not patch:
        raise LinkError(f"`git diff {against}` is empty: nothing differs here.")
    return f"{to[0] if to else branch}.diff", patch


def _print_answer(
    args: argparse.Namespace, place: Place, data: dict, asked: str, until: float
) -> bool:
    """Print the message that answers ``asked``; whether it came in time."""
    cursor, others = data["cursor"], 0
    with place.listening():
        while time.time() < until:
            news = next_news(place, cursor, until, peek=True)
            cursor = news["cursor"]
            for message in news["messages"]:
                if message["reply_to"] != asked:
                    others += message["id"] not in data.get("seen", [])
                    continue
                print(json.dumps(message) if args.json else message["text"], flush=True)
                place.update(seen=[*place.load().get("seen", []), message["id"]])
                if others:
                    remark(f"{others} other new messages: kt-link wait --for 0")
                return True
    return False
