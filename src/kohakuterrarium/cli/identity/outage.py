"""``kt config provider outage``: what happens while a provider does not answer."""

from typing import Any

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import table
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.profiles.outage import outage_policy, save_outage
from kohakuterrarium.llm.recovery.outage import OutagePolicy
from kohakuterrarium.studio.identity.llm.backends import get_backend, list_backends


def _print(policies: dict[str, OutagePolicy]) -> None:
    head = ("name", "asks again", "tries", "first wait")
    rows = (
        (
            name,
            say("on" if policy.enabled else "off"),
            policy.tries or say("no end"),
            say("{seconds} s", seconds=f"{policy.first_wait:g}"),
        )
        for name, policy in policies.items()
    )
    print("\n".join(table(map(say, head), rows)))


def outage_cli(
    name: str | None,
    state: str | None = None,
    tries: int | None = None,
    first_wait: float | None = None,
) -> int:
    """Show the setting of ``name`` or of every usable provider, or change it.

    ``state`` is on, off or default.
    """
    if not name:
        usable = (
            row["name"]
            for row in list_backends()
            if row["available"] and not row["exclusive_to"]
        )
        _print({one: outage_policy(one) for one in usable})
        return 0
    if get_backend(name) is None:
        there = ", ".join(sorted(row["name"] for row in list_backends()))
        unknown = "There is no provider '{name}'. There are: {names}"
        print(say(unknown, name=name, names=there))
        return 1
    given = {"tries": tries, "first_wait": first_wait}
    fields: dict[str, Any] = {k: v for k, v in given.items() if v is not None}
    if state in ("on", "off"):
        fields["enabled"] = state == "on"
    try:
        if state == "default":
            save_outage(name, None)
        policy = save_outage(name, fields) if fields else outage_policy(name)
    except ConfigError as exc:
        print(reason(exc))
        return 1
    _print({name: policy})
    return 0
