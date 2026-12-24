"""``kt config provider outage``: what happens while a provider does not answer."""

from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.profiles.outage import outage_policy, save_outage
from kohakuterrarium.llm.recovery.outage import OutagePolicy
from kohakuterrarium.studio.identity.llm.backends import get_backend, list_backends


def _line(name: str, policy: OutagePolicy) -> str:
    state = "on" if policy.enabled else "off"
    tries = policy.tries or "no end"
    return f"{name:<24} {state:<5} {tries!s:<7} {policy.first_wait:g} s"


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
        print(f"{'Name':<24} {'Asks':<5} {'Tries':<7} First wait")
        for row in list_backends():
            if row["available"] and not row["exclusive_to"]:
                print(_line(row["name"], outage_policy(row["name"])))
        return 0
    if get_backend(name) is None:
        print(f"Provider not found: {name}")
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
        print(exc)
        return 1
    print(_line(name, policy))
    return 0
