"""The model that writes the summary of a compaction: one setting for every creature.

It lies beside the default model. A worker machine without one of its own uses the
setting of its host.
"""

from collections.abc import Awaitable, Callable

from kohakuterrarium.llm.demo.profile import is_demo
from kohakuterrarium.llm.presets import store
from kohakuterrarium.llm.presets.names import renewed
from kohakuterrarium.llm.presets.store import (
    load_presets,
    model_settings,
    serialize_user_data,
)
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.backends import (
    load_backends,
    profile_update,
    write_yaml_locked,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What a creature's ``compact_model`` says to use its own model whatever the setting.
CREATURES_OWN = frozenset({"inherit", "default", "parent"})

HostSetting = Callable[[], Awaitable[str]]
_host_setting: HostSetting | None = None


def get_compact_model() -> str:
    """The saved model for the compactions of every creature, ``""`` for its own."""
    return renewed(store.get_compact_model())


@profile_update()
def set_compact_model(identifier: str) -> None:
    """Save the model for compactions; an empty one means the creature's own."""
    presets = load_presets(include_remote=False)
    if is_demo(identifier, presets):
        raise ValueError("The demo is no model and cannot write summaries")
    login_consent.choose(identifier.partition("/")[0])
    settings = {**model_settings(), "compact_model": identifier}
    write_yaml_locked(
        serialize_user_data(
            presets,
            load_backends(include_remote=False),
            **settings,
        )
    )


def follow_host(setting: HostSetting | None) -> None:
    """On a worker: ``setting`` asks the host and gets what its model needs."""
    global _host_setting
    _host_setting = setting


async def compact_model_for(configured: str | None) -> str:
    """The model that summarizes for a creature, ``""`` for the creature's own.

    ``configured`` is the ``compact_model`` of the creature, which comes first.
    """
    name = (configured or "").strip() or get_compact_model()
    if not name and _host_setting is not None:
        try:
            name = await _host_setting()
        except Exception as exc:
            logger.warning("the host's model for compactions not read", error=str(exc))
    return "" if name.lower() in CREATURES_OWN else name


__all__ = [
    "CREATURES_OWN",
    "compact_model_for",
    "follow_host",
    "get_compact_model",
    "set_compact_model",
]
