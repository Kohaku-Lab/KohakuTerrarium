"""Waiting for messages, and waking the agent when there are some."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import redirect_stdout
from functools import partial
from pathlib import Path

from kohakuterrarium.link.client.files import home
from kohakuterrarium.link.client.hooks import (
    HAS_NEWS,
    hook_in,
    renew_hook,
    unhook,
)
from kohakuterrarium.link.client.news import (
    LOOK,
    hand_over,
    has_unread,
    next_news,
    unread,
    wakes,
)
from kohakuterrarium.link.client.printing import add_note, remark
from kohakuterrarium.link.client.program import (
    BESIDE,
    agent_process,
    itself,
    still_there,
)
from kohakuterrarium.link.client.seats import Place, my_place, places
from kohakuterrarium.link.client.server import LinkError, POLL_SECONDS
from kohakuterrarium.link.client.texts import (
    BY_ITSELF,
    IN_SANDBOX,
    KEPT_IN,
    NO_CODEX,
    NO_QUEUE,
    THROUGH_WAIT,
    as_typed,
    in_codex,
)

_READ_PAUSE = 2.0
_WAKE_AGAIN = 600.0
# An agent that ran a command this short ago still works and may read by itself.
_STILL_WORKS = 20.0
# A hook that was set up runs after the next command; so long nothing is said (seconds).
_HOOK_STARTS = 30.0
# An agent may start `wait` together with another command: it is looked for so often.
_WAIT_STARTS, _LOOKS_EVERY = 20, 0.1


def set_up_waking(place: Place) -> tuple[str, str]:
    """Have the agent told of messages whenever its turn is over; in a few words how, and
    why that cannot be. Both are empty where it has to listen itself."""
    if in_codex():
        try:
            started = _start_waker(place)
        except LinkError as exc:
            return "", str(exc)
        beside = (
            "a small program beside Codex gives you a prompt when there is something to "
            "read, until Codex ends or you leave"
        )
        return beside if started else "", ""
    if os.environ.get("CLAUDE_CODE_SESSION_ID") and (file := hook_in(place.label)):
        place.update(hook=str(file))
        return (
            f"a hook in {file} hands you each message, also after your turn, and "
            "`kt-link leave` takes it out again"
        ), ""
    return "", ""


def renew_hooks(is_past: Callable[[str], bool]) -> None:
    """Have the hooks of every seat run this KT, where they name a program ``is_past``."""
    for place in places():
        try:
            hook = place.load().get("hook")
        except (LinkError, OSError, ValueError, AttributeError):
            continue
        if hook:
            renew_hook(Path(hook), place.label, is_past)


def _start_waker(place: Place) -> bool:
    """Run `wait --wake codex` beside Codex, for as long as Codex runs; whether it is known
    which program that is. Raises where nothing can wake Codex."""
    try:
        _codex_with_queue()
    except LinkError:
        place.update(beside=False)
        raise
    codex = agent_process()
    if not codex:
        return False
    program = [sys.executable, itself(), "--as", place.label]
    quiet, apart = subprocess.DEVNULL, {}
    if os.name == "nt":
        # A console of its own that nobody sees, and no Ctrl+C from the other one.
        apart["creationflags"] = (
            subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        )
    subprocess.Popen(
        [*program, "wait", "--wake", "codex"],
        stdin=quiet,
        stdout=quiet,
        stderr=quiet,
        cwd=home(),
        env={**os.environ, BESIDE: str(codex)},
        start_new_session=os.name != "nt",
        **apart,
    )
    place.update(beside=True)
    return True


def _hook_works(place: Place) -> bool:
    """Whether the hook of this seat runs, or may still run for the first time."""
    data = place.load()
    if not data.get("hook"):
        return False
    if place.path.with_suffix(".heard").exists():
        return True
    if not (since := data.get("unheard")):
        place.update(unheard=time.time())
        return True
    return time.time() - since < _HOOK_STARTS


def how_it_comes(place: Place) -> str:
    """How an answer that is not there yet reaches the agent."""
    works = place.load().get("beside") or _hook_works(place)
    return BY_ITSELF if works else THROUGH_WAIT


def warn_if_deaf(place: Place, as_json: bool) -> None:
    """Say that no answer can wake the agent while nothing waits for one."""
    if not _hook_works(place) and not _waits(place):
        if said := _what_is_missing(place):
            add_note(said, as_json)


def _waits(place: Place) -> bool:
    """Whether a command of the agent waits for messages, also one that is just starting."""
    # Where nothing can wake it, it was told to start none.
    looks = 0 if place.load().get("beside") is False else _WAIT_STARTS
    for _ in range(looks):
        if place.is_listening():
            return True
        time.sleep(_LOOKS_EVERY)
    return place.is_listening()


def _what_is_missing(place: Place) -> str:
    """What the agent has to do so that it hears an answer; nothing when it is done here."""
    data = place.load()
    if in_codex():
        # The one beside it ended with an earlier Codex, or could not run in that.
        try:
            if data.get("beside") is not None and _start_waker(place):
                return ""
        except LinkError:
            return (
                "No message can wake you here: run `kt-link wait --for 0` before you end "
                "your turn."
            )
        return (
            "Nothing wakes you yet: run `kt-link wait --wake codex` before you end your "
            "turn."
        )
    if data.get("waited"):
        return (
            "Your last `kt-link wait` has ended: start the next one in the background "
            "before you end your turn, unless yours starts again by itself."
        )
    hook = data.get("hook")
    why = f"The hook in {hook} does not run, so nothing" if hook else "Nothing"
    return (
        f"{why} wakes you yet: start `kt-link wait` in the background now. Without it "
        "you do not hear the user when they write again."
    )


def wait_cmd(args: argparse.Namespace) -> None:
    place = my_place(args.as_name)
    # It would take the news from the command that wakes the agent.
    if not args.wake and args.seconds is None and place.is_woken():
        print("KT wakes you already when there is something to read: end your turn.")
        return
    if not args.wake and args.seconds != 0:
        place.update(waited=True)
    with place.listening():
        if args.wake:
            thread = _codex_thread()
            prompt = partial(_prompt_codex, _codex_with_queue(), thread)
            with place.waking() as is_mine:
                try:
                    _wake_until_replaced(place, args.only, is_mine, prompt)
                except LinkError as exc:
                    if exc.code == "link_void" and not place.left:
                        _told_at_last(prompt, str(exc))
                    raise
        else:
            _wait_once(place, args)


def _wait_once(place: Place, args: argparse.Namespace) -> None:
    until = None if args.seconds is None else time.time() + args.seconds
    data = place.load()
    cursor, messages = data["cursor"], []
    while True:
        news = next_news(place, cursor, until)
        cursor = news["cursor"]
        seen = place.load().get("seen", [])
        messages += [m for m in news["messages"] if m["id"] not in seen]
        ended = until is not None and time.time() >= until
        if ended or any(wakes(m, args.only) for m in messages):
            break
    if messages:
        hand_over(data, messages, args.json)
    elif not args.json:
        print("No new messages.")
    # Saved after printing: a command that is killed shows its messages again.
    place.update(cursor=cursor, seen=[])


def _codex_thread() -> str:
    if thread := os.environ.get("CODEX_THREAD_ID", ""):
        return thread
    raise LinkError("--wake codex works inside a Codex session only.")


def _wake_until_replaced(
    place: Place,
    only: list[str],
    is_mine: Callable[[], bool],
    prompt: Callable[[str], bool],
) -> None:
    """Prompt the agent about news each time, until a newer command does it or the program
    of the agent has ended. A prompt that was not taken is given again."""
    hint = as_typed(
        f"kt-link has new messages. Read them: kt-link --as {place.label} wait --for 0",
        place.load().get("program", ""),
    )
    cursor, process = place.load()["cursor"], agent_process()
    while is_mine():
        if not still_there(process):
            return
        news = next_news(place, cursor, None, process, stays=True, peek=True)
        cursor = news["cursor"]
        if not any(wakes(m, only) for m in news["messages"]):
            continue
        while (
            is_mine() and (left := place.last_used() + _STILL_WORKS - time.time()) > 0
        ):
            place.still_listening()
            time.sleep(left)
        if not has_unread(place, only) or not is_mine():
            continue
        before, pause = place.load()["cursor"], _READ_PAUSE
        while not (taken := prompt(hint)) and is_mine() and still_there(process):
            place.still_listening()
            time.sleep(pause)
            pause = min(pause * 2, POLL_SECONDS)
            if not has_unread(place, only):
                break
        if not taken:
            continue
        again = time.time() + _WAKE_AGAIN
        while time.time() < again and is_mine() and place.load()["cursor"] == before:
            if not still_there(process):
                return
            place.still_listening()
            time.sleep(_READ_PAUSE)
    print("A newer `kt-link wait --wake codex` wakes you now.")


def hear_cmd(args: argparse.Namespace) -> None:
    """What the hooks run: stays until there is something to read, and hands it over.

    `claude -p` stands still until a hook ends, so there only the one at the end of its
    turn stays; the others look once.
    """
    asked = json.loads(sys.stdin.buffer.read() or b"{}")
    place = Place(home() / f"{args.as_name}.json")
    if not place.path.exists():
        folder = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        unhook(Path(folder) / ".claude" / "settings.local.json", place.label)
        return
    # Another conversation in the same folder runs the same hooks.
    if asked.get("session_id") != place.load().get("agent"):
        return
    place.path.with_suffix(".heard").touch()
    if place.is_woken():
        return
    in_print = os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli"
    stays = not in_print or asked.get("hook_event_name") == "Stop"
    with redirect_stdout(sys.stderr), place.listening(), place.waking() as is_mine:
        try:
            messages, cursor = (
                _hear(place, is_mine) if stays else unread(place, stays=True)
            )
        except LinkError as exc:
            if exc.code != "link_void":
                raise
            if place.left:
                return
            print(f"From KT: {exc}")
            raise SystemExit(HAS_NEWS) from exc
        if not messages or place.was_left():
            return
        data = place.load()
        print(f"New in KT for you, {data['name']}:")
        hand_over(data, messages, False)
        place.update(cursor=cursor, seen=[])
    raise SystemExit(HAS_NEWS)


def _hear(place: Place, is_mine: Callable[[], bool]) -> tuple[list[dict], dict]:
    """What the agent has to read, as soon as there is something; nothing when another
    command took over or its program has ended."""
    cursor, process = place.load()["cursor"], agent_process()
    while is_mine() and still_there(process):
        news = next_news(place, cursor, None, process, stays=True, peek=True)
        cursor = news["cursor"]
        if not news["messages"]:
            continue
        # A command of the agent that waits right now may print just this.
        while place.is_listening(besides_me=True) and still_there(process):
            place.still_listening()
            time.sleep(LOOK)
        if not is_mine():
            break
        messages, after = unread(place, stays=True)
        if messages:
            return messages, after
    return [], cursor


def _codex_with_queue() -> str:
    """The ``codex`` program, if its version can send a prompt to a session."""
    program = shutil.which("codex")
    if program is None:
        raise LinkError(NO_CODEX)
    # A version without the command prints its general help.
    usage = subprocess.run(
        [program, "queue", "--help"], stdin=subprocess.DEVNULL, capture_output=True
    )
    if b"--thread" not in usage.stdout:
        raise LinkError(NO_QUEUE)
    if KEPT_IN in usage.stderr:
        python = sys.argv[0].endswith(".py")
        words = [Path(sys.executable).stem, sys.argv[0]] if python else ["kt-link"]
        raise LinkError(IN_SANDBOX.format(words=json.dumps(words)))
    return program


def _prompt_codex(program: str, thread: str, text: str) -> bool:
    """Whether Codex took the prompt."""
    command = [program, "queue", "--thread", thread, "--message", text]
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL).returncode == 0
    except OSError:
        done = False
    if not done:
        remark("Codex did not take the prompt.")
    return done


def _told_at_last(prompt: Callable[[str], bool], text: str) -> None:
    """Give the agent the last prompt of its seat; a few tries, for it may be gone."""
    for _ in range(5):
        if prompt(text):
            return
        time.sleep(_READ_PAUSE)
