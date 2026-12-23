"""Runs one attempt to connect and prints what it reports."""

import asyncio
import os
import sys
import webbrowser
from typing import Any

from kohakuterrarium.cli.setup.prompts import Prompts
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.flow import SetupFlow


def has_browser() -> bool:
    """Whether a browser opened from here appears before the user."""
    if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"):
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def run_attempt(
    flow: SetupFlow,
    request: ConnectRequest,
    prompts: Prompts,
    lang: str,
    *,
    quiet: bool = False,
) -> dict[str, Any]:
    """The last event: ``done``, ``problem`` or ``models``.

    ``quiet`` prints only what the user has to act on.
    """
    return asyncio.run(_run(flow, request, prompts, lang, quiet))


async def _run(
    flow: SetupFlow, request: ConnectRequest, prompts: Prompts, lang: str, quiet: bool
) -> dict[str, Any]:
    attempt = flow.connect(request, lang)
    event: dict[str, Any] = {}
    async for event in attempt.events():
        match event["type"]:
            case "sign_in":
                prompts.say(event["text"]["text"])
                if has_browser():
                    webbrowser.open(event["url"])
                if event.get("paste"):
                    prompts.say(event["paste_text"]["text"])
                    question = prompts.text("cli.code")
                    code = await asyncio.to_thread(prompts.line, question)
                    attempt.paste_code(code)
                else:
                    prompts.say(prompts.text("sign_in.waiting"))
            case "check" if not quiet:
                mark = "ok " if event["state"] == "ok" else "..."
                prompts.say(f"  {mark} {event['text']['text']}")
            case "notice" | "note" if not quiet:
                prompts.say(event["text"]["text"])
    return event


def print_problem(prompts: Prompts, problem: dict[str, Any]) -> None:
    """Title, cause and the raw text of a problem."""
    prompts.say()
    prompts.say(problem["title"]["text"])
    prompts.say(problem["cause"]["text"])
    if problem["detail"]:
        prompts.say(prompts.text("cli.details", text=problem["detail"]))


__all__ = ["has_browser", "print_problem", "run_attempt"]
