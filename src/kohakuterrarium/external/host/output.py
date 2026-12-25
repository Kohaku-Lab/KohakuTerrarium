"""Output sinks a harness reports a turn through.

Everything goes through the creature's output router, so renderers, session
recording, run captures and output wiring see the same events a normal turn
produces. Sinks for interfaces the creature does not declare drop their input.
"""

import hashlib
import uuid
from typing import Any

from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.llm.profiles.service_name import service_name
from kohakuterrarium.llm.stream.signs import Sign
from kohakuterrarium.parsing import TextEvent
from kohakuterrarium.parsing.events import AssistantImageEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TOOL_ACTIVITY_KINDS = frozenset(
    {"tool_start", "tool_update", "tool_done", "tool_error"}
)
COMPACTION_ACTIVITY_KINDS = frozenset({"compact_start", "compact_done"})
_USAGE_KEYS = (
    "prompt_tokens",
    "completion_tokens",
    "cached_tokens",
    "total_tokens",
    "reasoning_tokens",
    "cache_creation_input_tokens",
)


def job_of(name: str, call_id: Any) -> str:
    """The job id of the call that the harness knows as ``name`` and ``call_id``: always
    the same for the two."""
    if not call_id:
        return f"{name}_{uuid.uuid4().hex[:8]}"
    return f"{name}_{hashlib.sha256(str(call_id).encode()).hexdigest()[:12]}"


class HostOutputMixin:
    """``emit_*`` sinks and the per-turn text / thought buffers."""

    creature: Any

    def _init_output_state(self) -> None:
        self._turn_text = SpokenText()
        self._thoughts: list[str] = []
        self._turn_end_reason: str | None = None
        # What the harness said went wrong in the current turn.
        self.turn_error = ""
        self._warned_drops: set[str] = set()

    @property
    def turn_text(self) -> str:
        """Text emitted so far in the current turn, a paragraph between messages."""
        return self._turn_text.text

    @property
    def turn_end_reason(self) -> str | None:
        """The reason given to :meth:`end_turn`, or ``None`` while the turn runs."""
        return self._turn_end_reason

    def _begin_turn(self) -> None:
        self.turn_is_over()
        self._turn_text = SpokenText()
        self._thoughts = []
        self._turn_end_reason = None
        self.turn_error = ""

    def _drop(self, interface: str, sink: str) -> bool:
        """True (and warn once) when ``interface`` is not declared."""
        if self.supports(interface):
            return False
        if interface not in self._warned_drops:
            self._warned_drops.add(interface)
            logger.warning(
                "External creature called a sink for an undeclared interface",
                creature=self.creature.config.name,
                interface=interface,
                sink=sink,
            )
        return True

    def _ended(self, sink: str) -> bool:
        if self._turn_end_reason is None:
            return False
        logger.warning(
            "External creature emitted after end_turn; dropped",
            creature=self.creature.config.name,
            sink=sink,
        )
        return True

    async def emit_text(self, chunk: str) -> None:
        """Stream assistant text to every output, like model text."""
        if not chunk or self._ended("emit_text"):
            return
        self._answers()
        await self._flush_thoughts()
        self._turn_text.add(chunk)
        await self.creature.output_router.route(TextEvent(text=chunk))

    async def emit_thought(self, chunk: str) -> None:
        """Buffer reasoning text; published as one reasoning record per round."""
        if not chunk:
            return
        self.hears(Sign.THINKS)
        if self._drop("thoughts", "emit_thought"):
            return
        if self._ended("emit_thought"):
            return
        self._thoughts.append(chunk)

    async def _flush_thoughts(self) -> None:
        if not self._thoughts:
            return
        text = "".join(self._thoughts)
        self._thoughts = []
        turn_index, branch_id, _ = output_turn(self.creature)
        self.creature.output_router.notify_activity(
            "assistant_reasoning",
            f"turn {turn_index} assistant reasoning",
            metadata={
                "reasoning_content": text,
                "turn_index": turn_index,
                "branch_id": branch_id,
            },
        )

    async def emit_activity(self, kind: str, payload: dict[str, Any]) -> None:
        """Report a harness built-in tool (or compaction) so it shows like a KT tool.

        ``kind`` is ``tool_start`` / ``tool_update`` / ``tool_done`` /
        ``tool_error`` (``activity``) or ``compact_start`` / ``compact_done``
        (``compaction``). ``payload`` carries ``id``, ``name`` and, by kind,
        ``args``, ``output``, ``error`` or ``detail``.

        Raises:
            ValueError: ``kind`` is not one of those names.
        """
        if kind in COMPACTION_ACTIVITY_KINDS:
            if self._drop("compaction", "emit_activity"):
                return
            self.creature.output_router.notify_activity(
                f"harness_{kind}",
                str(payload.get("detail") or ""),
                metadata=dict(payload),
            )
            if kind == "compact_done":
                self.creature.repeat_notes()
                self._ends("compaction")
            else:
                self._begins("compaction")
            return
        if kind not in TOOL_ACTIVITY_KINDS:
            raise ValueError(
                f"Unknown external activity {kind!r}; expected one of "
                f"{sorted(TOOL_ACTIVITY_KINDS | COMPACTION_ACTIVITY_KINDS)}"
            )
        if self._drop("activity", "emit_activity") or self._ended("emit_activity"):
            return
        await self._flush_thoughts()
        await self.creature._flush_output()
        self._turn_text.note(kind)
        name = str(payload.get("name") or "tool")
        job_id = job_of(name, payload.get("id"))
        _, label = make_job_label(job_id)
        router = self.creature.output_router
        match kind:
            case "tool_start":
                self._begins(job_id)
                args = dict(payload.get("args") or {})
                router.notify_activity(
                    "tool_start",
                    f"[{label}] "
                    + " ".join(f"{k}={str(v)[:40]}" for k, v in args.items())[:80],
                    metadata={
                        "job_id": job_id,
                        "tool_name": name,
                        "args": args,
                        "background": False,
                        "harness_builtin": True,
                    },
                )
            case "tool_update":
                router.notify_activity(
                    "tool_update",
                    f"[{label}] {payload.get('detail', '')}",
                    metadata={"job_id": job_id, "tool_name": name, **payload},
                )
            case _:
                output = payload.get("output", "")
                if isinstance(output, list):
                    output = content_parts_to_dicts(output)
                error = payload.get("error") or ""
                failed = kind == "tool_error" or bool(error)
                metadata = {
                    "job_id": job_id,
                    "tool_name": name,
                    "output": output,
                    "output_preview": str(output)[:5000],
                    "exit_code": 1 if failed else 0,
                    "harness_builtin": True,
                }
                if failed:
                    metadata.update(
                        error=error or "failed", final_state="error", result=output
                    )
                router.notify_activity(
                    "tool_error" if failed else "tool_done",
                    f"[{label}] {'ERROR: ' + str(error) if failed else 'OK'}",
                    metadata=metadata,
                )
                self._ends(job_id)

    async def emit_usage(self, usage: dict[str, Any]) -> None:
        """Report token usage and context fill for the current harness round.

        Keys: the usual ``prompt_tokens`` / ``completion_tokens`` /
        ``cached_tokens`` / ``total_tokens`` / ``reasoning_tokens``, plus
        ``context_used`` (tokens in the harness context), ``context_size`` (its
        window) and ``cost_usd`` (what the round costs by API, when the harness
        knows it). ``prompt_tokens`` is all input of the round, the cached part
        included; without it ``context_used`` counts, and the other way round.
        """
        if self._drop("usage", "emit_usage"):
            return
        creature = self.creature
        normalized = {k: int(usage[k]) for k in _USAGE_KEYS if usage.get(k) is not None}
        if usage.get("context_used") is not None:
            normalized["context_used"] = int(usage["context_used"])
            normalized.setdefault("prompt_tokens", normalized["context_used"])
        normalized.setdefault("prompt_tokens", 0)
        normalized.setdefault("completion_tokens", 0)
        normalized.setdefault(
            "total_tokens",
            normalized["prompt_tokens"] + normalized["completion_tokens"],
        )
        if usage.get("cost_usd") is not None:
            normalized["cost_usd"] = float(usage["cost_usd"])
        size = usage.get("context_size")
        if size and int(size) != getattr(creature.llm, "_profile_max_context", 0):
            creature.llm._profile_max_context = int(size)
            creature._publish_session_info()
        creature.controller._last_usage = normalized
        creature._emit_token_usage(creature.controller)

    async def emit_image(
        self, url: str, *, detail: str = "auto", revised_prompt: str | None = None
    ) -> None:
        """Show an image the harness produced, like a model-generated image."""
        if self._drop("images", "emit_image") or self._ended("emit_image"):
            return
        self._answers()
        await self._flush_thoughts()
        await self.creature.output_router.route(
            AssistantImageEvent(
                url=url,
                detail=detail,
                source_type="external",
                source_name=self.creature.config.name,
                revised_prompt=revised_prompt,
            )
        )

    async def end_turn(self, reason: str = "done", error: str | None = None) -> None:
        """Close the turn's output; later sink calls in this turn are dropped.

        ``error`` reports a harness-side failure the same way a provider error
        is reported for a normal creature, under the name of the harness.
        """
        if self._turn_end_reason is not None:
            return
        await self._flush_thoughts()
        await self.creature._flush_output()
        self._turn_end_reason = reason
        self.turn_is_over()
        if error:
            self.turn_error = error
            name = service_name(self.creature.llm)
            self.creature.output_router.notify_activity(
                "processing_error",
                f"[{name}] {error}",
                metadata={"error_type": name, "error": error},
            )
