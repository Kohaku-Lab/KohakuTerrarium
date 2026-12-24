"""The setting of each provider for the time its service does not answer.

Kept under ``outage`` in the profile file by the name of the provider, built-in
ones included; only what differs from the default is written.
"""

from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.profiles.backends import (
    load_yaml_store,
    profile_update,
    write_yaml_locked,
)
from kohakuterrarium.llm.recovery.outage import OutagePolicy, outage_fields
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

OUTAGE = "outage"

# What the host of this worker has set, by provider.
_remote: dict[str, dict[str, Any]] = {}


def set_remote_outage(provider: str, fields: Any) -> None:
    """Take the host's setting for a provider whose model this worker runs."""
    _remote[provider] = dict(fields) if isinstance(fields, dict) else {}


def clear_remote_outages() -> None:
    """Forget what the host has set."""
    _remote.clear()


def saved_outage(provider: str) -> dict[str, Any]:
    """What the user has set for ``provider``; empty for the default."""
    written = load_yaml_store().get(OUTAGE)
    entry = written.get(provider) if isinstance(written, dict) else None
    if entry is None:
        entry = _remote.get(provider)
    try:
        return outage_fields(entry)
    except ConfigError as exc:
        logger.warning("Outage setting ignored", provider=provider, error=str(exc))
        return {}


def with_setting() -> list[str]:
    """The providers for which something else than the default is set."""
    written = load_yaml_store().get(OUTAGE)
    return [str(name) for name in written] if isinstance(written, dict) else []


def outage_policy(provider: str, own: Any = None) -> OutagePolicy:
    """What holds for ``provider``; ``own`` are the fields a creature's config names."""
    return OutagePolicy().changed(saved_outage(provider)).changed(own)


@profile_update()
def save_outage(provider: str, fields: Any) -> OutagePolicy:
    """Change the named fields for ``provider``; None returns it to the default.

    Raises:
        ConfigError: a field is unknown or has a value that means nothing.
    """
    policy = OutagePolicy()
    if fields is not None:
        policy = policy.changed(saved_outage(provider)).changed(fields)
    default = OutagePolicy().to_dict()
    entry = {k: v for k, v in policy.to_dict().items() if v != default[k]}
    write_yaml_locked(_with_entry(load_yaml_store(), provider, entry))
    return policy


def without_outage(store: dict[str, Any], provider: str) -> dict[str, Any]:
    """``store`` without the setting of a provider that is deleted."""
    return _with_entry(store, provider, {})


def _with_entry(
    store: dict[str, Any], provider: str, entry: dict[str, Any]
) -> dict[str, Any]:
    written = store.get(OUTAGE)
    kept = {k: v for k, v in store.items() if k != OUTAGE}
    settings = dict(written) if isinstance(written, dict) else {}
    settings.pop(provider, None)
    if entry:
        settings[provider] = entry
    return {**kept, OUTAGE: settings} if settings else kept


__all__ = [
    "clear_remote_outages",
    "outage_policy",
    "save_outage",
    "saved_outage",
    "set_remote_outage",
    "with_setting",
    "without_outage",
]
