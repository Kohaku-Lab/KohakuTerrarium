"""One attempt to connect a model, on screen while it runs."""

import asyncio
import time
from contextlib import aclosing
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Component, Node, Prompt

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.sign_in.browser import has_browser
from kohakuterrarium.studio.setup.connect.attempt import Attempt
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.terminal.ktui.format import clock

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell


BY_CODE = {"type": "by_code"}
# a check that takes this many seconds says how long it has run
SHOWN_AFTER = 3.0


class AttemptCard:
    """Lists the checks as they pass and shows the page of a sign-in; esc stops it.

    A sign-in in the browser can go on with a code instead: ``BY_CODE``.
    """

    def __init__(self, shell: "KtuiShell", attempt: Attempt, lang: str) -> None:
        self._shell = shell
        self._attempt = attempt
        self._lang = lang
        self._lines: list[str] = []
        self._running = False
        # when the check that runs began
        self._began = 0.0
        self._url = ""
        self._pastes = ""
        self._code_instead = False
        self._changed = asyncio.Event()
        self._node: Node | None = None

    async def run(self) -> dict[str, Any] | None:
        """The last event, ``done``, ``problem`` or ``models``, or ``BY_CODE``.

        None when stopped.
        """
        reading = asyncio.create_task(self._read())
        ticking = asyncio.create_task(self._tick())
        try:
            while not reading.done():
                self._changed.clear()
                changed = asyncio.create_task(self._changed.wait())
                panel = asyncio.create_task(
                    self._shell.panel(self._panel(), on_open=self._opened)
                )
                try:
                    await asyncio.wait(
                        {reading, panel, changed}, return_when=asyncio.FIRST_COMPLETED
                    )
                finally:
                    self._node = None
                    changed.cancel()
                    if not panel.done():
                        panel.cancel()
                        await asyncio.wait({panel})
                if panel.cancelled() or reading.done():
                    continue
                if panel.result() == "code" and self._code_instead:
                    return BY_CODE
                if not self._answered(panel.result()):
                    return None
            return await reading
        finally:
            ticking.cancel()
            reading.cancel()
            await asyncio.gather(reading, ticking, return_exceptions=True)

    def _answered(self, answer: Any) -> bool:
        """Act on what the user did; False stops the attempt."""
        if answer == "copy" or (self._pastes and answer is not None and not answer):
            self._copy()
            return True
        if self._pastes and answer and str(answer).strip():
            try:
                self._attempt.paste_code(str(answer).strip())
            except InvalidRequestError as wrong:
                self._shell.app.notify(str(wrong), "warning")
            else:
                self._pastes = ""
            return True
        # a panel that closed because the next one takes its place
        return answer is None and self._changed.is_set()

    def _copy(self) -> None:
        self._shell.app.copy(self._url)
        self._shell.app.notify(self._text("ktui.copied"), "success")

    async def _read(self) -> dict[str, Any]:
        event: dict[str, Any] = {}
        async with aclosing(self._attempt.events()) as events:
            async for event in events:
                match event["type"]:
                    case "check":
                        self._check(event["state"] == "ok", event["text"]["text"])
                    case "notice":
                        self._line(event["text"]["text"])
                    case "note":
                        self._shell.app.notify(event["text"]["text"], "warning")
                    case "sign_in":
                        self._sign_in(event)
        return event

    async def _tick(self) -> None:
        """A check that takes long shows for how long it runs."""
        while True:
            await asyncio.sleep(1)
            if self._running and self._node is not None:
                self._node.update(body=self._body())

    def _sign_in(self, event: dict[str, Any]) -> None:
        self._url = event["url"]
        self._line(event["text"]["text"])
        if event.get("paste"):
            self._line(event["paste_text"]["text"])
        else:
            self._line(self._text("sign_in.waiting"))
        # What the user brings back: the ``code`` of the page, or its ``address``.
        self._pastes = event.get("field", "code") if event.get("paste") else ""
        self._code_instead = not self._pastes and not event.get("code")
        if has_browser():
            self._shell.app.open_url(self._url)
        elif self._pastes:
            # The prompt has no buttons, and a folded address cannot be marked whole.
            self._copy()
        self._changed.set()

    def _check(self, passed: bool, line: str) -> None:
        """A finished check takes the row of its beginning."""
        if self._running:
            self._lines.pop()
        self._running = False
        self._line(f"{'✓' if passed else '…'} {line}")
        self._running = not passed
        self._began = time.monotonic()

    def _line(self, line: str) -> None:
        self._running = False
        self._lines.append(line)
        if self._node is not None and not self._pastes:
            self._node.update(body=self._body())

    def _opened(self, node: Node) -> None:
        if not self._pastes:
            self._node = node
            node.update(body=self._body())

    def _panel(self) -> Component:
        if self._pastes:
            asked = "address_back" if self._pastes == "address" else "code"
            question = [*self._lines, self._text(f"ktui.{asked}")]
            return Prompt(question="\n".join(question))
        actions = [{"id": "cancel", "label": self._text("ktui.cancel")}]
        if self._url:
            copy = {"id": "copy", "label": self._text("ktui.copy")}
            actions.insert(0, copy)
        if self._code_instead:
            by_code = {"id": "code", "label": self._text("ktui.by_code")}
            actions.insert(1, by_code)
        return Card(
            title=self._text("ktui.connecting"), body=self._body(), actions=actions
        )

    def _body(self) -> str:
        lines = list(self._lines)
        waited = time.monotonic() - self._began
        if self._running and waited >= SHOWN_AFTER:
            lines[-1] += f"  {clock(waited)}"
        return "\n\n".join([*lines, self._text("ktui.esc")])

    def _text(self, key: str) -> str:
        return text(key, self._lang)


__all__ = ["BY_CODE", "AttemptCard"]
