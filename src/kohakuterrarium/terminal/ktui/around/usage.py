"""What all sessions used and cost, and what is left of subscriptions (``/usage``)."""

from typing import TYPE_CHECKING

from kohakuterrarium.studio.usage.report import DAYS, MOST_DAYS, days_of
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.format import literal
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.wording.language import system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# the days a key shows
SPANS = {"1": 1, "7": DAYS, "3": 30}


async def show_usage(shell: "KtuiShell", asked: str = "") -> None:
    """The use of the last days, ``asked`` of them; the keys show other spans."""
    days = days_of(asked)
    if days is None:
        text = "The number of days is from 1 to {most}, not {days}"
        shell.app.notify(say(text, most=MOST_DAYS, days=asked), "error")
        return
    try:
        while True:
            shell.app.notify(say("adding up what the sessions used…"), "info", ttl=2)
            where = {"days": days, "language": system_language()}
            told = await shell.kt.get("/api/usage/report", **where)
            keys = {
                key: say("{n} days", n=span) if span > 1 else say("today")
                for key, span in SPANS.items()
                if span != days
            }
            keys["l"] = say("limits and sign-ins")
            title = f"{say('Usage')} · {say('{n} days', n=days)}"
            pressed = await read(shell, title, as_markdown(told["text"]), keys)
            if pressed == "l":
                await shell.kt.open_page("settings/providers")
            if pressed not in SPANS:
                return
            days = SPANS[pressed]
    except RemoteError as exc:
        shell.kt.refused(exc)


def as_markdown(text: str) -> str:
    """The report with its headings in bold and every other line as it is."""
    out = []
    for line in text.splitlines():
        if line.startswith("- "):
            out.append(f"- {literal(line[2:])}")
        elif line.endswith((":", "：")):
            out += ["", f"**{literal(line)}**", ""]
        else:
            out += ["", literal(line)]
    return "\n".join(out).strip()


__all__ = ["show_usage"]
