"""Runs one attempt to connect and prints what it reports."""

import asyncio
from typing import Any

from kohakuterrarium.cli.setup.prompts import Prompts
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.sign_in.browser import has_browser, open_page
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.flow import SetupFlow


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
                    await open_page(event["url"])
                if event.get("paste"):
                    prompts.say(event["paste_text"]["text"])
                    await _bring_code(attempt, prompts, event["field"])
                else:
                    prompts.say(prompts.text("sign_in.waiting"))
            case "check" if not quiet:
                mark = "ok " if event["state"] == "ok" else "..."
                prompts.say(f"  {mark} {event['text']['text']}")
            case "notice" | "note" if not quiet:
                prompts.say(event["text"]["text"])
    return event


async def _bring_code(attempt: Any, prompts: Prompts, field: str) -> None:
    """Ask for the ``code`` of the page, or its ``address``, until it is the right one."""
    question = prompts.text("cli.address_back" if field == "address" else "cli.code")
    while True:
        code = await asyncio.to_thread(prompts.line, question)
        try:
            return attempt.paste_code(code)
        except InvalidRequestError as wrong:
            prompts.say(str(wrong))


def print_problem(
    prompts: Prompts, problem: dict[str, Any], *, explained: bool = False
) -> None:
    """Title, cause, the words of the service and the raw text of a problem;
    ``explained`` adds what helps."""
    prompts.say()
    prompts.say(problem["title"]["text"])
    prompts.say(problem["cause"]["text"])
    if said := problem.get("said"):
        prompts.say(said["text"])
    for action in problem["actions"] if explained else ():
        if "text" in action:
            prompts.say(action["text"])
    if problem["detail"]:
        prompts.say(prompts.text("cli.details", text=problem["detail"]))


__all__ = ["print_problem", "run_attempt"]
