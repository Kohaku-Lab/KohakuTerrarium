"""Scripted external creature for tests of the external-creature surface.

``ScriptedExternalCreature`` plays a queue of turn scripts through
``self.host`` and records what KT hands it, so packages can test their
bindings and KT can test its defaults without a real harness. Narrow its
``interfaces`` in a subclass to exercise an undeclared-interface default.

A turn script is a list of steps:

- ``("text", s)`` / ``("thought", s)`` / ``("usage", dict)`` / ``("image", url)``
- ``("tool", name, args)`` and ``("subagent", name, task)`` through the host
- ``("builtin", name, args, output)``: a harness built-in tool, asking
  ``pre_tool_hook`` first when ``plugin_hooks`` is declared
- ``("approval", title, options)``
- ``("wait",)``: park until ``interrupt_turn`` or :meth:`release`
- ``("end", reason)`` or ``("end", reason, error)``
- ``("raise", message)``: fail the turn
- a coroutine function ``step(creature, inputs)``

Without a queued script a turn echoes its inputs as ``"echo: <text>"``.
"""

import asyncio
from collections import deque
from typing import Any, ClassVar

from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.external.assembly import ExternalCreature
from kohakuterrarium.external.types import INTERFACES, ExternalInput


class ScriptedExternalCreature(ExternalCreature):
    """External creature whose harness is a deterministic script."""

    interfaces: ClassVar[frozenset[str]] = INTERFACES - {"history_edit"}
    default_turns: ClassVar[list[list[Any]]] = []

    def __init__(
        self,
        config: AgentConfig,
        *,
        turns: list[list[Any]] | None = None,
        **kwargs: Any,
    ) -> None:
        self.turns: deque[list[Any]] = deque(
            turns if turns is not None else list(self.default_turns)
        )
        self.received: list[list[ExternalInput]] = []
        self.steered: list[list[ExternalInput]] = []
        self.results: list[Any] = []
        self.calls: list[str] = []
        self.models: list[tuple[str, dict[str, Any]]] = []
        self.restored: dict[str, Any] | None = None
        self.forked: tuple[dict[str, Any], str] | None = None
        self.prompts: list[str] = []
        self.counter = 0
        self._gate: asyncio.Event | None = None
        self._stop_requested = False
        super().__init__(config, **kwargs)

    def queue(self, *turns: list[Any]) -> None:
        """Append turn scripts to play in order."""
        self.turns.extend(turns)

    def release(self) -> None:
        """Let a turn parked on a ``("wait",)`` step continue."""
        if self._gate is not None:
            self._gate.set()

    def is_parked(self) -> bool:
        """Whether a turn waits on a ``("wait",)`` step."""
        return self._gate is not None and not self._gate.is_set()

    async def open_harness(self) -> None:
        self.calls.append("open")

    async def close_harness(self) -> None:
        self.calls.append("close")

    async def run_turn(self, inputs: list[ExternalInput]) -> None:
        self.received.append(list(inputs))
        self.counter += 1
        self._stop_requested = False
        script = self.turns.popleft() if self.turns else None
        if script is None:
            text = " ".join(item.text for item in inputs)
            await self.host.emit_text(f"echo: {text}")
            return
        for step in script:
            if self._stop_requested:
                await self.host.end_turn("interrupted")
                return
            await self._play(step, inputs)

    async def _play(self, step: Any, inputs: list[ExternalInput]) -> None:
        host = self.host
        if callable(step):
            await step(self, inputs)
            return
        match step:
            case ("text", text):
                await host.emit_text(text)
            case ("thought", text):
                await host.emit_thought(text)
            case ("usage", usage):
                await host.emit_usage(usage)
            case ("image", url):
                await host.emit_image(url)
            case ("tool", name, args):
                self.results.append(
                    await host.execute_tool(name, args, f"c{self.counter}")
                )
            case ("subagent", name, task):
                self.results.append(await host.run_subagent(name, task))
            case ("builtin", name, args, output):
                await self._builtin(name, args, output)
            case ("approval", title, options):
                self.results.append(await host.request_approval(title, "", options))
            case ("wait",):
                self._gate = asyncio.Event()
                await self._gate.wait()
            case ("end", reason):
                await host.end_turn(reason)
            case ("end", reason, error):
                await host.end_turn(reason, error)
            case ("raise", message):
                raise RuntimeError(message)
            case _:
                raise ValueError(f"Unknown script step {step!r}")

    async def _builtin(self, name: str, args: dict[str, Any], output: str) -> None:
        host = self.host
        call_id = f"b{self.counter}x{len(self.results)}"
        if self.supports("plugin_hooks"):
            decision = await host.pre_tool_hook(name, args)
            self.results.append(decision)
            if not decision.allowed:
                await host.emit_activity(
                    "tool_start", {"id": call_id, "name": name, "args": args}
                )
                await host.emit_activity(
                    "tool_error",
                    {"id": call_id, "name": name, "error": decision.message},
                )
                return
            args = decision.args
        await host.emit_activity(
            "tool_start", {"id": call_id, "name": name, "args": args}
        )
        await host.emit_activity(
            "tool_done", {"id": call_id, "name": name, "output": output}
        )

    async def steer(self, inputs: list[ExternalInput]) -> None:
        self.steered.append(list(inputs))

    async def interrupt_turn(self) -> None:
        self.calls.append("interrupt")
        self._stop_requested = True
        self.release()

    def harness_state(self) -> dict[str, Any]:
        return {"counter": self.counter}

    async def restore_harness(self, state: dict[str, Any]) -> None:
        self.calls.append("restore")
        self.restored = dict(state)
        self.counter = int(state.get("counter", 0))

    def harness_place(self) -> str:
        return f"after {self.counter}"

    async def fork_harness(self, state: dict[str, Any], place: str) -> None:
        self.calls.append("fork")
        self.forked = dict(state), place
        self.counter = int(place.rpartition(" ")[2])

    async def set_model(self, model: str, options: dict[str, Any]) -> None:
        self.models.append((model, dict(options)))

    async def system_prompt_changed(self, prompt: str) -> None:
        self.prompts.append(prompt)
