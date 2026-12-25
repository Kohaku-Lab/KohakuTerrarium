"""Budget Enforcer Plugin — hard-stop when the token budget is exhausted.

Demonstrates:
  - post_llm_call: track cumulative usage after each request
  - on_call_end: end the running turn with StopTurn
  - pre_llm_call: refuse a request with PluginBlockError
  - State persistence: survive session resume via get_state/set_state
  - Options: configurable budget and warn threshold

The built-in `budget` plugin counts turns, tool calls and time; this one counts
tokens, for a whole session.

Usage in config.yaml:
    plugins:
      - name: budget_enforcer
        type: custom
        module: ./plugins/budget_enforcer.py
        class: BudgetEnforcerPlugin
        options:
          max_tokens: 500000      # Count prompt and completion tokens together.
          warn_at_pct: 80         # Emit one warning before hard exhaustion.
"""

from kohakuterrarium.modules.plugin import (
    BasePlugin,
    CallEnd,
    PluginBlockError,
    PluginContext,
    StopTurn,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class BudgetEnforcerPlugin(BasePlugin):
    """Persist token usage and refuse further requests once the budget is used up."""

    name = "budget_enforcer"
    priority = 2  # Budget gating must precede other LLM-call transforms.

    def __init__(self, max_tokens: int = 500_000, warn_at_pct: float = 80):
        super().__init__()
        self._max_tokens = max_tokens
        self._warn_at = max_tokens * warn_at_pct / 100
        self._total_input = 0
        self._total_output = 0
        self._ctx: PluginContext | None = None

    @property
    def _total(self) -> int:
        return self._total_input + self._total_output

    @property
    def _exhausted(self) -> bool:
        return self._total >= self._max_tokens

    async def on_load(self, context: PluginContext) -> None:
        self._ctx = context
        # Session state keeps cumulative usage intact after resume.
        self._total_input = int(context.get_state("total_input") or 0)
        self._total_output = int(context.get_state("total_output") or 0)
        logger.info(
            "Budget enforcer loaded",
            budget=self._max_tokens,
            used=self._total,
        )

    async def post_llm_call(
        self, messages: list[dict], response: str, usage: dict, **kwargs
    ) -> None:
        """Accumulate and persist usage; warn when the threshold is crossed."""
        before = self._total
        self._total_input += usage.get("prompt_tokens", 0)
        self._total_output += usage.get("completion_tokens", 0)

        if self._ctx:
            self._ctx.set_state("total_input", self._total_input)
            self._ctx.set_state("total_output", self._total_output)

        if before < self._warn_at <= self._total:
            logger.warning(
                "Token budget warning", used=self._total, budget=self._max_tokens
            )

    async def on_call_end(self, call: CallEnd) -> StopTurn | None:
        """End a turn that is at work: the user reads the reason."""
        if self._exhausted:
            return StopTurn(f"the token budget of {self._max_tokens} is used up")
        return None

    async def pre_llm_call(self, messages: list[dict], **kwargs) -> list[dict] | None:
        """Refuse the request of a new turn; the turn ends with this error."""
        if self._exhausted:
            raise PluginBlockError(
                f"The token budget of {self._max_tokens} is used up. Raise max_tokens "
                "or start a new session."
            )
        return None  # None keeps the messages.

    async def on_agent_stop(self) -> None:
        logger.info(
            "Budget summary",
            input_tokens=self._total_input,
            output_tokens=self._total_output,
            total=self._total,
            budget=self._max_tokens,
        )
