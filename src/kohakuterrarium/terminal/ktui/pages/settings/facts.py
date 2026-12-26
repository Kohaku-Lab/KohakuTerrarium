"""What the read-only sections of the Settings page say: the environment a creature sees,
what the session cost so far, and the installed packages.
"""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.llm.cost import add_cost, made_media, no_cost
from kohakuterrarium.modules.subagent.side import ROLE
from kohakuterrarium.packages.installed.newer import Newer
from kohakuterrarium.terminal.ktui.format import one_line, tokens
from kohakuterrarium.terminal.ktui.history.spent import (
    Usage,
    cost_together,
    made_words,
    money,
    money_in_short,
)
from kohakuterrarium.terminal.ktui.pages.settings.rows import Row
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.terrarium.creature.ops import agent_env
from kohakuterrarium.utils.wording.language import system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# names that commonly carry secrets are not shown (as the web's Env section)
SECRET_PARTS = (
    "secret",
    "key",
    "token",
    "password",
    "pass",
    "private",
    "auth",
    "credential",
)
VALUE_MAX = 400


def env_rows(agent: Any) -> list[Row]:
    """The creature's environment, secrets left out (a session in a server: the server's)."""
    remote = getattr(agent, "remote_env", None)
    env = remote if isinstance(remote, dict) else agent_env(agent).get("env", {})
    return [
        Row(k, one_line(str(v), VALUE_MAX))
        for k, v in sorted(env.items())
        if not any(part in k.lower() for part in SECRET_PARTS)
    ]


def _used(usage: Usage) -> str:
    """The cost of a conversation and its tokens."""
    used = say(
        "in {prompt} (cache {cached}) · out {out}",
        prompt=tokens(usage.tokens_in),
        cached=tokens(usage.cached),
        out=tokens(usage.tokens_out),
    )
    return f"{money(usage.cost)} · {used}"


def _is_side(child: dict[str, Any]) -> bool:
    """Whether the report is of a question asked with ``/btw``."""
    return ROLE in (child.get("name"), child.get("subagent"))


def cost_rows(shell: "KtuiShell") -> tuple[str, list[Row]]:
    """The session's cost, and the share of each creature and of its sub-agents.

    A creature that left has one row, with what its sub-agents cost; it opens its
    conversation.
    """
    rows = []
    total = no_cost()
    for entry in shell.entries.values():
        u = entry.view.usage
        name = entry.view.name
        if u.tokens_in or u.tokens_out:
            rows.append(Row(name, f"{_used(u)} · {u.model or '?'}"))
        media = cost_together(c for c in u.children.values() if made_media(c))
        asked = [c for c in u.children.values() if _is_side(c)]
        others = [
            c for c in u.children.values() if not _is_side(c) and not made_media(c)
        ]
        if others:
            who = many(len(others), "{n} sub-agent", "{n} sub-agents")
            rows.append(Row(f"{name}: {who}", money(cost_together(others))))
        if asked:
            what = say("side conversations (/btw)")
            rows.append(Row(f"{name}: {what}", money(cost_together(asked))))
        if what := made_words(media):
            rows.append(Row(f"{name}: {what}", money(media)))
        add_cost(total, u.whole_cost())
    for name, u in shell.gone.not_here().items():
        label = say("{name} left", name=name)
        rows.append(Row(label, _used(u), f"left:{name}", say("read")))
        add_cost(total, u.cost)
    if not rows:
        return say("nothing yet"), [Row(say("nothing used yet"), faint=True)]
    if len(rows) > 1:
        rows.insert(0, Row(say("all together"), money(total)))
    return money_in_short(total), rows


def installed_rows(
    installed: list[dict[str, Any]], newer: dict[str, Newer], old: list[str]
) -> list[Row]:
    """The installed packages with their versions, and what is newer than one; ``old``
    names those of which this KT still runs the former code."""
    rows = []
    for package in installed:
        ahead = newer.get(package["name"])
        said = ahead and say(
            ahead.sentence, version=ahead.version, command=ahead.command
        )
        waits = package["name"] in old and say("used once you open KT again")
        detail = " · ".join(filter(None, (str(package["version"]), said, waits)))
        rows.append(Row(package["name"], detail))
    return rows


def package_rows(packages: list[Any]) -> list[Row]:
    """The installed packages' parts, by kind."""
    groups: dict[str, list[Row]] = {}
    for p in packages:
        row = Row(p.name, one_line(p.described(system_language()) or "", VALUE_MAX))
        groups.setdefault(str(p.type), []).append(row)
    rows: list[Row] = []
    for kind, parts in sorted(groups.items()):
        rows += [Row(say(kind), head=True), *parts]
    return rows
