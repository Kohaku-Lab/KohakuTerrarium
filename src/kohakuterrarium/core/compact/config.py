"""When a conversation is compacted, and how far."""

from dataclasses import dataclass, field, fields
from typing import Any

from kohakuterrarium.core.config.check.limits import compact_mistakes
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.wording.config_values import is_number

# The context size of a model that does not tell its own.
DEFAULT_MAX_TOKENS = 256_000


@dataclass
class CompactConfig:
    """The limits of the compactions of one conversation."""

    # The context size of the model, which the shares below refer to.
    max_tokens: int = DEFAULT_MAX_TOKENS
    # A number of tokens beside the share of the window; the smaller one counts.
    at_most: int | None = None
    threshold: float = 0.80
    target: float = 0.50
    # The last turns, which stay as they are.
    keep_recent_turns: int = 8
    enabled: bool = True
    cooldown_seconds: float = 30.0
    # The model that writes the summary: ``None`` follows the setting for all
    # creatures, ``"inherit"`` is the creature's own.
    compact_model: str | None = None
    # From how many tokens on it is compacted while the creature is idle, shortly
    # before its provider forgets it: ``None`` follows the setting for all, 0 is never.
    when_idle: int | None = None
    # The ``max_tokens`` that the user wrote, which another model does not change.
    stated_tokens: int | None = field(default=None, init=False)
    # The length that its host keeps the conversation to where nobody chose one.
    usual: int | None = field(default=None, init=False)
    # The length that the user chose for this conversation, before which ``at_most``,
    # ``usual`` and ``stated_tokens`` give way; 0 is all that the model holds.
    chosen: int | None = field(default=None, init=False)

    @property
    def window_share(self) -> int:
        """The prompt size that the window alone allows before compaction."""
        return int(self.max_tokens * self.threshold)

    @property
    def kept_to(self) -> int:
        """The number of tokens beside the share of the window; 0 without one."""
        if self.chosen is not None:
            return self.chosen
        return min(filter(None, (self.at_most, self.usual)), default=0)

    @property
    def starts_at(self) -> int:
        """The prompt size at which compaction starts."""
        return min(self.window_share, self.kept_to or self.window_share)

    @property
    def aims_at(self) -> int:
        """The prompt size a compaction works towards."""
        return int(min(self.max_tokens, self.kept_to or self.max_tokens) * self.target)

    def follow_window(self, window: int) -> None:
        """Take the context size of another model; what the user wrote stays if it fits
        and no length was chosen since."""
        stated = self.stated_tokens if self.chosen is None else None
        self.max_tokens = min(window, stated or window)


def compact_config(
    stated: Any, window: int = DEFAULT_MAX_TOKENS, **defaults: Any
) -> CompactConfig:
    """The ``compact:`` block of a creature; an empty key keeps its default.

    ``window`` is the context size of the model, ``defaults`` replace those of
    ``CompactConfig``. Raises ConfigError for a limit that is no number, unless
    compaction is off.
    """
    for mistake in compact_mistakes("compact", stated):
        raise ConfigError(mistake)
    known = {one.name for one in fields(CompactConfig) if one.init}
    given = {k: v for k, v in (stated or {}).items() if k in known and v is not None}
    if is_number(window):
        defaults["max_tokens"] = window
    config = CompactConfig(**{**defaults, **given})
    config.stated_tokens = given.get("max_tokens")
    return config
