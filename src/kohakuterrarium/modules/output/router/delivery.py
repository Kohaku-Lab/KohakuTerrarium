"""Calls of the outputs: one from outside KT that fails holds up nobody else."""

from collections.abc import Iterable
from inspect import isawaitable
from typing import Any

from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import (
    Part,
    Tell,
    in_steps,
    is_own,
    run_step,
)

logger = get_logger(__name__)


class OutputDeliveryMixin:
    """How :class:`OutputRouter` calls its outputs, and what it says of their faults."""

    def _init_delivery_state(self) -> None:
        # Hears what the user has to know of an output from outside KT.
        self.tell_note: Tell | None = None
        self._parts: dict[int, Part] = {}
        self._failed: set[tuple[type, str]] = set()
        self._told: set[int] = set()

    def part_of(self, output: OutputModule) -> Part | None:
        """The output as a part from outside KT; None for one of KT itself."""
        known = self._parts.get(id(output))
        if known is not None and known.about is output:
            return known
        if is_own(output):
            return None
        names = [name for name, one in self.named_outputs.items() if one is output]
        name = names[0] if names else type(output).__name__
        known = self._parts[id(output)] = Part(name, output, tell=self.tell_note)
        self._told.discard(id(output))
        return known

    def output_failed(self, output: OutputModule, hook: str, error: Exception) -> None:
        """Log what ``output`` raised, once in full for each hook, and tell the user once."""
        first = (type(output), hook) not in self._failed
        self._failed.add((type(output), hook))
        said = str(error) or type(error).__name__
        log = logger.warning if first else logger.debug
        log(
            "Output failed",
            output=type(output).__name__,
            hook=hook,
            error=said,
            exc_info=error if first else None,
        )
        known = self.part_of(output)
        if known is None or self.tell_note is None or id(output) in self._told:
            return
        self._told.add(id(output))
        note = {"kind": "output_failed", "part": known.name, "error": said}
        self.tell_note(note, output)

    async def give(self, output: OutputModule, hook: str, *args: Any) -> None:
        """Call one method of ``output``; only what one of KT itself raises goes on."""
        known = self.part_of(output)
        if known is None:
            answer = getattr(output, hook)(*args)
            if isawaitable(answer):
                await answer
            return
        try:
            await in_steps(known, getattr(output, hook), *args)
        except Exception as e:
            self.output_failed(output, hook, e)

    async def give_all(
        self, outputs: Iterable[OutputModule], hook: str, *args: Any
    ) -> None:
        """Call each of ``outputs``, then raise the first fault that goes on."""
        fault = None
        for output in outputs:
            try:
                await self.give(output, hook, *args)
            except Exception as e:
                fault = fault or e
        if fault is not None:
            raise fault

    def show(self, output: OutputModule, hook: str, *args: Any, **kwargs: Any) -> None:
        """Call a method of ``output`` that is not awaited; a fault goes no further."""
        try:
            run_step(self.part_of(output), getattr(output, hook), *args, **kwargs)
        except Exception as e:
            self.output_failed(output, hook, e)


__all__ = ["OutputDeliveryMixin"]
