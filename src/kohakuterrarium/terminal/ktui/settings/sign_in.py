"""Credentials for a provider, given inside ktui: ``/login``, Settings and the first run.

* Codex: a card with the sign-in page, or with a code where no browser is at hand or on
  request; esc or "cancel" ends it, and so does leaving ktui.
* Every other provider: its API key, typed hidden.
* :meth:`SignIn.choose` asks which provider first; "another server" adds one of your own.
"""

import asyncio
from typing import TYPE_CHECKING

from kohakutui.ui import Card, Confirm, Node, Picker, Prompt

from kohakuterrarium.llm.profiles.resolve import load_backends
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.sign_in.browser import has_browser
from kohakuterrarium.llm.sign_in.failure import CODE_WARNING
from kohakuterrarium.studio.identity.api_keys import (
    get_existing_key,
    list_keys_payload,
    remove_key,
    set_key,
)
from kohakuterrarium.studio.identity.codex.oauth import get_status, login_async
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.settings.look import tell_look
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# offered first; the others follow in KT's own order
COMMON = ("openai", "anthropic", "gemini", "openrouter")
# signed in by their own tools, or not a model provider: no key to ask for
KEYLESS = {"grok-subscription", "credential"}
ANOTHER = "another:"
BY_CODE = {"id": "code", "label": "Use a code"}


def signs_in_with_browser(backend: LLMBackend | None) -> bool:
    """Codex at its own endpoint; behind another base URL it takes a key."""
    return (
        backend is not None and backend.backend_type == "codex" and not backend.base_url
    )


def provider_items() -> list[dict]:
    """The providers a key can be given to, as picker items."""
    backends = load_backends()
    rows = [
        row
        for row in list_keys_payload()
        if row["backend_type"] not in KEYLESS
        and not signs_in_with_browser(backends.get(row["provider"]))
    ]
    rank = {name: i for i, name in enumerate(COMMON)}
    rows.sort(key=lambda row: rank.get(row["provider"], len(rank)))
    items = [
        {
            "label": row["provider"],
            "detail": say("has a key") if row["has_key"] else None,
            "value": row["provider"],
        }
        for row in rows
    ]
    items.append(
        {
            "label": say("+ another server"),
            "detail": say("a base URL of your own"),
            "value": ANOTHER,
            "tone": "info",
        }
    )
    return items


class SignIn:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def choose(self) -> bool:
        """Asks which provider, then for its key; True once a key was saved."""
        shell = self.shell
        name = await shell.panel(
            Picker(
                items=provider_items(),
                title=say("API key · which provider?"),
                placeholder=say("type to search"),
            )
        )
        if name == ANOTHER:
            added = await shell.config_edit.provider("")
            if added:
                await shell.config_edit.model(f"{added}/")
            return bool(added)
        return bool(name) and await self.key(str(name))

    async def provider(self, name: str) -> bool:
        """Signs in to ``name`` as ``kt login`` does; True when there are credentials now."""
        backend = load_backends().get(name)
        if backend is None:
            self.shell.app.notify(say("unknown provider: {name}", name=name), "error")
            return False
        if signs_in_with_browser(backend):
            return await self._codex()
        if program := PROGRAMS.get(name):
            way = "{name} has a sign-in of its own: run {command} in a terminal"
            told = say(way, name=program.name, command=program.sign_in)
            self.shell.app.notify(told, "info")
            return False
        if not any(row["provider"] == name for row in list_keys_payload()):
            self.shell.app.notify(
                say("{name} keeps its own sign-in: KT stores no key for it", name=name),
                "info",
            )
            return False
        return await self.key(name)

    # -- keys -----------------------------------------------------------

    async def key(self, provider: str) -> bool:
        """Asks for ``provider``'s key; an empty answer removes a stored one."""
        shell = self.shell
        removable = bool(get_existing_key(provider))
        question = say("API key for {provider}") + (
            " · empty removes it" if removable else ""
        )
        key = await shell.panel(
            Prompt(
                question=say(question, provider=provider),
                placeholder=say("paste the key"),
                secret=True,
            )
        )
        if key is None or not (key.strip() or removable):
            return False
        try:
            if key.strip():
                set_key(provider, key.strip())
            else:
                remove_key(provider)
        except Exception as exc:
            shell.app.notify(say("key not saved: {why}", why=exc), "error")
            return False
        if key.strip():
            shell.app.notify(say("{provider}: key saved", provider=provider), "success")
            shell.spawn(tell_look(shell, provider))
            return True
        if get_existing_key(provider):
            # the stored key is gone, but the environment still provides one
            shell.app.notify(
                say(
                    "{provider}: stored key removed · still set from the environment",
                    provider=provider,
                ),
                "warning",
            )
        else:
            shell.app.notify(
                say("{provider}: key removed", provider=provider), "success"
            )
        return False

    # -- Codex ----------------------------------------------------------

    async def _codex(self) -> bool:
        shell = self.shell
        status = get_status()
        if status["authenticated"] and not status.get("expired"):
            if not await shell.panel(
                Confirm(question=say("Already signed in to codex. Sign in again?"))
            ):
                return True
        waiting = _Waiting()
        login = waiting.begin()
        try:
            while not login.done():
                panel = asyncio.create_task(
                    shell.panel(waiting.card(), on_open=waiting.opened)
                )
                try:
                    await asyncio.wait(
                        {login, panel}, return_when=asyncio.FIRST_COMPLETED
                    )
                finally:
                    waiting.node = None
                    if not panel.done():
                        panel.cancel()
                        await asyncio.wait({panel})
                if panel.cancelled():
                    break
                answer = panel.result()
                if answer == "copy" and waiting.url:
                    shell.app.copy(waiting.url)
                elif answer == "code":
                    login.cancel()
                    await asyncio.gather(login, return_exceptions=True)
                    login = waiting.begin("code")
                elif answer != "copy" and not login.done():
                    shell.app.notify(say("codex: sign-in cancelled"), "info")
                    return False
            try:
                await login
            except Exception as exc:
                logger.warning("ktui sign-in failed", error=str(exc))
                shell.app.notify(
                    say(
                        "codex: not signed in · {why}",
                        why=one_line(reason_of(exc), 300),
                    ),
                    "error",
                )
                return False
            shell.app.notify(say("codex: signed in"), "success")
            return True
        finally:
            login.cancel()
            await asyncio.gather(login, return_exceptions=True)


class _Waiting:
    """One sign-in as it runs, and what the card shows of it."""

    def __init__(self):
        self.url = ""
        self.code = ""
        self.way = ""
        self.node: Node | None = None

    def begin(self, way: str = "") -> asyncio.Task:
        """Start the sign-in; ``way`` as in ``oauth_login``."""
        self.url = self.code = ""
        self.way = way or ("browser" if has_browser() else "code")
        return asyncio.create_task(
            login_async(
                on_device_code=self.device, on_browser_url=self.browser, way=self.way
            )
        )

    def browser(self, url: str) -> None:
        self.url = url
        self._redraw()

    def device(self, url: str, code: str, seconds: int) -> None:
        self.url, self.code = url, code
        self._redraw()

    def opened(self, node: Node) -> None:
        self.node = node
        self._redraw()

    def card(self) -> Card:
        return Card(
            title=say("Sign in to Codex with your ChatGPT account"),
            body=self._body(),
            actions=[
                {"id": "copy", "label": say("Copy the address")},
                *(
                    []
                    if self.way == "code"
                    else [{**BY_CODE, "label": say(BY_CODE["label"])}]
                ),
                {"id": "cancel", "label": say("Cancel")},
            ],
        )

    def _body(self) -> str:
        if self.code:
            parts = [
                say(
                    "On any device: open {url} and enter **{code}**.",
                    url=self.url,
                    code=self.code,
                ),
                say(CODE_WARNING),
            ]
        elif self.url:
            parts = [say("Your browser opens [the sign-in page]({url}).", url=self.url)]
        else:
            return say("Starting the sign-in · esc cancels")
        parts.append(say("Waiting for you to finish there · esc cancels"))
        return "\n\n".join(parts)

    def _redraw(self) -> None:
        if self.node is not None:
            self.node.update(body=self._body())
