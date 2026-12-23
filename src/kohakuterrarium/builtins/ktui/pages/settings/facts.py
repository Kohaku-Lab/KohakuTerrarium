"""What the read-only sections of the Settings page say: the environment a creature sees,
what the session cost so far, and the installed packages.
"""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.ktui.format import one_line, tokens
from kohakuterrarium.builtins.ktui.pages.settings.rows import Row
from kohakuterrarium.terrarium.creature.ops import agent_env

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

# USD per 1M tokens (input / cached input / output), by model-name prefix (the web's table)
MODEL_PRICES = {
    "gpt-4o-mini": (0.15, 0.075, 0.6),
    "gpt-4o": (2.5, 1.25, 10),
    "claude-fable-5-2": (8, 0.2, 40),
    "claude-opus-5-6": (4, 0.2, 20),
    "claude-opus-5-5": (4, 0.2, 20),
    "claude-opus-4-6": (5, 0.5, 25),
    "claude-sonnet-5-6": (2, 0.1, 10),
    "claude-sonnet-5-5": (2, 0.1, 10),
    "claude-sonnet-4-6": (3, 0.3, 15),
    "claude-haiku-5-5": (0.1, 0.01, 0.5),
    "claude-haiku-4-5": (1, 0.1, 5),
    "o1-mini": (3, 1.5, 12),
    "o1": (15, 7.5, 60),
}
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


def price_for(model: str) -> tuple[float, float, float] | None:
    name = model.split("@", 1)[0].rpartition("/")[2].lower().replace(".", "-")
    best = max((p for p in MODEL_PRICES if name.startswith(p)), key=len, default=None)
    return MODEL_PRICES[best] if best else None


def estimate(model: str, prompt: int, cached: int, completion: int) -> float | None:
    rate = price_for(model)
    if rate is None:
        return None
    cached = min(cached, prompt)
    return ((prompt - cached) * rate[0] + cached * rate[1] + completion * rate[2]) / 1e6


def env_rows(agent: Any) -> list[Row]:
    """The creature's environment, secrets left out (a session in a server: the server's)."""
    remote = getattr(agent, "remote_env", None)
    env = remote if isinstance(remote, dict) else agent_env(agent).get("env", {})
    return [
        Row(k, one_line(str(v), VALUE_MAX))
        for k, v in sorted(env.items())
        if not any(part in k.lower() for part in SECRET_PARTS)
    ]


def cost_rows(shell: "KtuiShell") -> tuple[str, list[Row]]:
    """The session's estimate, and each creature's share of it."""
    rows = []
    total = 0.0
    priced = False
    for entry in shell.entries.values():
        u = entry.view.usage
        if not (u.tokens_in or u.tokens_out):
            continue
        cost = estimate(u.model, u.tokens_in, u.cached, u.tokens_out)
        if cost is not None:
            total, priced = total + cost, True
        money = f"${cost:.4f}" if cost is not None else "no price"
        used = f"in {tokens(u.tokens_in)} (cache {tokens(u.cached)})"
        used += f" · out {tokens(u.tokens_out)} · {u.model or '?'}"
        rows.append(Row(entry.view.name, f"{money} · {used}"))
    if not rows:
        return "nothing yet", [Row("nothing used yet", faint=True)]
    return f"${total:.4f}" if priced else "no price", rows


def package_rows(packages: list[Any]) -> list[Row]:
    """The installed packages' parts, by kind."""
    groups: dict[str, list[Row]] = {}
    for p in packages:
        row = Row(p.name, one_line(p.description or "", VALUE_MAX))
        groups.setdefault(str(p.type), []).append(row)
    rows: list[Row] = []
    for kind, parts in sorted(groups.items()):
        rows += [Row(kind, head=True), *parts]
    return rows
