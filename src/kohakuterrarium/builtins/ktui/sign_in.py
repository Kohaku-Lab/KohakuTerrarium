"""Credentials for a provider, given inside ktui: ``/login``, Settings and the first run.

* Codex: a card with the sign-in page, or with a code where no browser is at hand or on
  request; esc or "cancel" ends it, and so does leaving ktui.
* Every other provider: its API key, typed hidden.
* :meth:`SignIn.choose` asks which provider first; "another server" adds one of your own.
"""

import asyncio
from typing import TYPE_CHECKING

from kohakutui.ui import Card, Confirm, Node, Picker, Prompt

from kohakuterrarium.builtins.ktui.format import one_line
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
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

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
            "detail": "has a key" if row["has_key"] else None,
            "value": row["provider"],
        }
        for row in rows
    ]
    items.append(
        {
            "label": "+ another server",
            "detail": "a base URL of your own",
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
                title="API key · which provider?",
                placeholder="type to search",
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
            self.shell.app.notify(f"unknown provider: {name}", "error")
            return False
        if signs_in_with_browser(backend):
            return await self._codex()
        if not any(row["provider"] == name for row in list_keys_payload()):
            self.shell.app.notify(
                f"{name} keeps its own sign-in: KT stores no key for it", "info"
            )
            return False
        return await self.key(name)

    # -- keys -----------------------------------------------------------

    async def key(self, provider: str) -> bool:
        """Asks for ``provider``'s key; an empty answer removes a stored one."""
        shell = self.shell
        hint = " · empty removes it" if get_existing_key(provider) else ""
        key = await shell.panel(
            Prompt(
                question=f"API key for {provider}{hint}",
                placeholder="paste the key",
                secret=True,
            )
        )
        if key is None or not (key.strip() or hint):
            return False
        try:
            if key.strip():
                set_key(provider, key.strip())
            else:
                remove_key(provider)
        except Exception as exc:
            shell.app.notify(f"key not saved: {exc}", "error")
            return False
        if key.strip():
            shell.app.notify(f"{provider}: key saved", "success")
            return True
        if get_existing_key(provider):
            # the stored key is gone, but the environment still provides one
            shell.app.notify(
                f"{provider}: stored key removed · still set from the environment",
                "warning",
            )
        else:
            shell.app.notify(f"{provider}: key removed", "success")
        return False

    # -- Codex ----------------------------------------------------------

    async def _codex(self) -> bool:
        shell = self.shell
        status = get_status()
        if status["authenticated"] and not status.get("expired"):
            if not await shell.panel(
                Confirm(question="Already signed in to codex. Sign in again?")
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
                    shell.app.notify("codex: sign-in cancelled", "info")
                    return False
            try:
                await login
            except Exception as exc:
                logger.warning("ktui sign-in failed", error=str(exc))
                shell.app.notify(
                    f"codex: not signed in · {one_line(str(exc), 90)}", "error"
                )
                return False
            shell.app.notify("codex: signed in", "success")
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
            title="Sign in to Codex with your ChatGPT account",
            body=self._body(),
            actions=[
                {"id": "copy", "label": "Copy the address"},
                *([] if self.way == "code" else [BY_CODE]),
                {"id": "cancel", "label": "Cancel"},
            ],
        )

    def _body(self) -> str:
        if self.code:
            parts = [
                f"On any device: open {self.url} and enter **{self.code}**.",
                CODE_WARNING,
            ]
        elif self.url:
            parts = [f"Your browser opens [the sign-in page]({self.url})."]
        else:
            return "Starting the sign-in · esc cancels"
        parts.append("Waiting for you to finish there · esc cancels")
        return "\n\n".join(parts)

    def _redraw(self) -> None:
        if self.node is not None:
            self.node.update(body=self._body())
