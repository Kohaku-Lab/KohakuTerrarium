"""From how many tokens on an idle conversation is compacted: one setting for all.

It lies beside the model for compactions. A worker machine without one of its own
uses the setting of its host.
"""

from collections.abc import Awaitable, Callable

from kohakuterrarium.llm.presets.store import (
    get_compact_when_idle,
    load_presets,
    model_settings,
    serialize_user_data,
)
from kohakuterrarium.llm.profiles.backends import (
    load_backends,
    profile_update,
    write_yaml_locked,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What the switch sets when nobody chose a number.
DEFAULT_TOKENS = 100_000

HostSetting = Callable[[], Awaitable[int]]
_host_setting: HostSetting | None = None


@profile_update()
def set_compact_when_idle(tokens: int) -> int:
    """Save from how many tokens on, 0 for never; answers what was saved.

    Raises ValueError for what is no number of tokens.
    """
    if type(tokens) is not int or tokens < 0:
        raise ValueError(f"A number of tokens is needed, or 0 for never: {tokens!r}")
    settings = {**model_settings(), "compact_when_idle": tokens}
    write_yaml_locked(
        serialize_user_data(
            load_presets(include_remote=False),
            load_backends(include_remote=False),
            **settings,
        )
    )
    return tokens


def follow_host(setting: HostSetting | None) -> None:
    """On a worker: ``setting`` asks the host."""
    global _host_setting
    _host_setting = setting


async def idle_tokens_for(stated: int | None) -> int:
    """From how many tokens on a creature is compacted while idle, 0 for never.

    ``stated`` is ``when_idle`` of its ``compact:`` block, which comes first.
    """
    if stated is not None:
        return int(stated)
    tokens = get_compact_when_idle()
    if not tokens and _host_setting is not None:
        try:
            tokens = await _host_setting()
        except Exception as exc:
            logger.warning("the host's setting for idle not read", error=str(exc))
    return tokens


__all__ = [
    "DEFAULT_TOKENS",
    "follow_host",
    "get_compact_when_idle",
    "idle_tokens_for",
    "set_compact_when_idle",
]
