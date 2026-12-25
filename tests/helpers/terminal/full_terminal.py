"""The full-screen terminal with outputs of creatures, and what a person reads there."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from textual.app import App
from textual.pilot import Pilot
from textual.widget import Widget
from textual.widgets import Button, Static
from textual.widgets._collapsible import CollapsibleTitle

from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.terminal.textual.app import AgentTUI, _safe_id
from kohakuterrarium.terminal.textual.output import TUIOutput
from kohakuterrarium.terminal.textual.session import TUISession
from tests.helpers.waiting import wait_until

HOSTILE = "[/red] [done] [/etc/passwd] [] [b]x"


def words(node: Widget | App) -> str:
    """Every text in a part of the screen, folded ones too, without its markup."""
    found = []
    for widget in [node, *node.query("*")]:
        if isinstance(widget, Button):
            found.append(widget.label.plain)
        elif isinstance(widget, (Static, CollapsibleTitle)):
            title = getattr(widget, "border_title", None)
            found += [widget.render_str(title).plain] if title else []
            found.append(str(widget.render()))
    return "\n".join(found)


class FullTerminal:
    def __init__(self, session: TUISession, pilot: Pilot, tabs: list[str]) -> None:
        self.session = session
        self.app: AgentTUI = session._app
        self.pilot = pilot
        self.outputs = {name: TUIOutput() for name in tabs or [""]}
        self.routers = {}
        for name, output in self.outputs.items():
            output._default_target = name
            output._tui = session
            self.routers[name] = OutputRouter(output)

    def tell(self, creature: str, kind: str, detail: str = "", **metadata) -> None:
        self.routers[creature].notify_activity(kind, detail, metadata=metadata)

    def chat(self, creature: str = "") -> str:
        place = f"#chat-{_safe_id(creature)}" if creature else "#chat-scroll"
        return words(self.app.query_one(place))

    async def reads(self, *texts: str, creature: str = "") -> str:
        """The conversation, once all of these are in it."""
        await wait_until(
            lambda: all(text in self.chat(creature) for text in texts),
            timeout=10,
            what=f"{texts} in the conversation",
        )
        return self.chat(creature)


@asynccontextmanager
async def full_terminal(
    *tabs: str, size: tuple[int, int] = (110, 40), **options
) -> AsyncIterator[FullTerminal]:
    session = TUISession(**options)
    if tabs:
        session.set_terrarium_tabs(list(tabs))
    await session.start()
    async with session._app.run_test(size=size) as pilot:
        yield FullTerminal(session, pilot, list(tabs))


__all__ = ["HOSTILE", "FullTerminal", "full_terminal", "words"]
