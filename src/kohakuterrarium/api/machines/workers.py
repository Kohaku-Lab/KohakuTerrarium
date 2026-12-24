"""Whether an account has to do with other machines at all."""

from typing import Any

from kohakuterrarium.terrarium.multi_node.record import record_of


def has_workers(state: Any, service: Any) -> bool:
    """Whether workers may join now, or one of ``service`` is away."""
    may_join = getattr(state, "lab_mode", "") == "lab-host"
    return may_join or bool(record_of(service).left)


__all__ = ["has_workers"]
