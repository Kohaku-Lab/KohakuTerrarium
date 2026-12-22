"""First run: the focused creature has no model it can use (no provider set up, no key), so
ktui offers to set one up here, as a question waiting above the input: sign in to Codex (a
ChatGPT subscription), give a provider's API key, or pick another model, each with the
dialogs Settings uses. Settings and /login do the same; the offer goes once there is a model.
"""

import asyncio
from typing import TYPE_CHECKING

from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

CHOICES = [
    {
        "id": "codex",
        "label": "sign in with Codex",
        "description": "a ChatGPT subscription",
    },
    {
        "id": "provider",
        "label": "use an API key",
        "description": "OpenAI, Anthropic, Gemini, ... or a server of your own",
    },
    {
        "id": "model",
        "label": "pick a model",
        "description": "one that is already set up",
    },
    {
        "id": "later",
        "label": "later",
        "description": "Settings or /login any time",
    },
]
# how often the offer checks whether a model was set up another way
CHECK_SECONDS = 1.0


def needs_model(shell: "KtuiShell") -> str | None:
    """Why the focused creature cannot answer yet, or None when it has a model."""
    if getattr(shell.engine, "keeps_running", False):
        return None  # a server's creature: its model is the server's
    llm = getattr(shell.focused.agent, "llm", None)
    if isinstance(llm, DeferredLLMProvider):
        # its first sentence: what follows names commands, which the offer replaces
        return llm.reason.partition(". ")[0].rstrip(".") or "no model is set up"
    return None


async def first_run(shell: "KtuiShell") -> None:
    """Offers model setup when the focused creature has none."""
    reason = needs_model(shell)
    if reason is None:
        return
    offer = asyncio.create_task(
        shell.interactions.ask(f"No model yet · {reason}", CHOICES)
    )
    try:
        while not offer.done() and needs_model(shell) is not None:
            await asyncio.wait({offer}, timeout=CHECK_SECONDS)
        if not offer.done():
            return
        choice = offer.result()
    finally:
        offer.cancel()
    entry = shell.focused
    match choice:
        case "codex":
            if await shell.sign_in.provider("codex"):
                await shell.settings.pick_model(entry)
        case "provider":
            if await shell.sign_in.choose():
                await shell.settings.pick_model(entry)
        case "model":
            await shell.settings.pick_model(entry)
        case _:
            shell.app.notify(
                "no model yet: Settings (alt+5) or /login sets one up", "warning"
            )


__all__ = ["first_run", "needs_model"]
