"""Per-agent running token totals, current context fill, and context window.

The ledger is the live source for the ``token_usage`` / ``context_tokens``
fields carried by creature status, ``session_info`` frames and ``token_usage``
activity frames. ``context_figures`` is the single source for the context sizes
those payloads report.
"""

from typing import Any

from kohakuterrarium.core.jobs.child_costs import ChildCosts
from kohakuterrarium.llm.cost import (
    add_cost,
    call_cost,
    cost_fields,
    estimated_cost,
    identity,
    no_cost,
)
from kohakuterrarium.llm.profiles.backends import is_subscription
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

given_rules = deferred("kohakuterrarium.core.given.part:given_rules")

logger = get_logger(__name__)

TOKEN_FIELDS = ("prompt", "completion", "cached", "total")

_PERSISTED_KEYS = (
    ("prompt", "total_input_tokens", "prompt_tokens"),
    ("completion", "total_output_tokens", "completion_tokens"),
    ("cached", "total_cached_tokens", "cached_tokens"),
)


def _as_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return 0
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def empty_token_usage() -> dict[str, int | float]:
    """Return the zero-valued ``token_usage`` shape."""
    return {**dict.fromkeys(TOKEN_FIELDS, 0), **no_cost()}


class TokenLedger:
    """Running token totals and last prompt size for one agent.

    Totals extend the agent's persisted ``<name>:token_usage`` slot. Each time
    a different store is seen the ledger takes the field-wise maximum of its
    own and the persisted totals, so resume, store merges and splits keep
    lifetime figures. ``context_tokens`` is the prompt size of the most recent
    LLM call, or the ``context_used`` it reports, and drops to zero when the conversation is compacted or cleared.
    ``total`` is always ``prompt + completion``. ``cost`` holds what the tokens
    cost, in the shape of :mod:`kohakuterrarium.llm.cost`. ``children`` holds what
    sub-agents and helpers cost, which is not in the totals. ``before`` is the part of
    ``cost`` from before the session was forked, and ``forked_at`` when that was.
    """

    def __init__(self) -> None:
        self.children = ChildCosts()
        self.prompt = 0
        self.completion = 0
        self.cached = 0
        self.cost = no_cost()
        self.before = no_cost()
        self.forked_at = 0.0
        self.context_tokens = 0
        self._context_known = False
        self._seeded_store: Any = None

    @property
    def total(self) -> int:
        return self.prompt + self.completion

    def seed(self, store: Any, namespace: str, llm: Any = None) -> None:
        """Merge persisted totals from ``store`` once per distinct store.

        Totals without a cost are estimated as tokens of ``llm``.
        """
        if store is None or store is self._seeded_store:
            return
        self._seeded_store = store
        try:
            raw = store.state.get(f"{namespace}:token_usage")
        except Exception:
            raw = None
        self._seed_before(store, namespace, llm)
        if not isinstance(raw, dict):
            return
        for field, persisted_key, event_key in _PERSISTED_KEYS:
            persisted = _as_int(raw.get(persisted_key, raw.get(event_key)))
            setattr(self, field, max(getattr(self, field), persisted))
        _raise_to(self.cost, _cost_of(raw, llm))
        if not self._context_known and "last_prompt_tokens" in raw:
            self.context_tokens = _as_int(raw.get("last_prompt_tokens"))
            self._context_known = True

    def _seed_before(self, store: Any, namespace: str, llm: Any) -> None:
        """Take over what was used before the session was forked."""
        try:
            raw = store.state.get(f"{namespace}:used_before")
        except Exception:
            raw = None
        if isinstance(raw, dict):
            _raise_to(self.before, _cost_of(raw, llm))
            self.forked_at = max(self.forked_at, float(raw.get("until") or 0))

    def own_cost(self) -> dict[str, float]:
        """What the tokens cost since the session was forked, or from its start."""
        return {name: max(0, v - self.before[name]) for name, v in self.cost.items()}

    def add(self, usage: dict[str, Any], llm: Any = None) -> dict[str, float]:
        """Account one call to ``llm``, take its prompt as context fill, return its cost."""
        prompt = _as_int(usage.get("prompt_tokens"))
        self.prompt += prompt
        self.completion += _as_int(usage.get("completion_tokens"))
        self.cached += _as_int(usage.get("cached_tokens"))
        self.context_tokens = _as_int(usage.get("context_used")) or prompt
        self._context_known = True
        cost = call_cost(llm, usage)
        add_cost(self.cost, cost)
        return cost

    def add_beside(self, used: dict[str, Any]) -> None:
        """Account tokens spent beside the conversation, with the cost they carry."""
        self.prompt += _as_int(used.get("prompt_tokens"))
        self.completion += _as_int(used.get("completion_tokens"))
        self.cached += _as_int(used.get("cached_tokens"))
        add_cost(self.cost, used)

    def reset_context(self) -> None:
        """Mark the conversation as rewritten: no prompt has been measured since."""
        self.context_tokens = 0
        self._context_known = True

    def totals(self) -> dict[str, int | float]:
        """Return the public ``token_usage`` shape."""
        return {
            "prompt": self.prompt,
            "completion": self.completion,
            "cached": self.cached,
            "total": self.total,
            **self.cost,
        }


def _cost_of(raw: dict[str, Any], llm: Any) -> dict[str, float]:
    """The cost of persisted totals; those without one are taken as tokens of ``llm``."""
    if cost := cost_fields(raw):
        return cost
    used = {
        event: _as_int(raw.get(key, raw.get(event)))
        for _, key, event in _PERSISTED_KEYS
    }
    provider, model = identity(llm)
    return estimated_cost(model, used, covered=is_subscription(provider))


def _raise_to(total: dict[str, float], known: dict[str, float]) -> None:
    for name, amount in known.items():
        total[name] = max(total[name], amount)


def usage_beside(used: dict[str, Any]) -> dict[str, int | float]:
    """Tokens spent beside a conversation in the ``token_usage`` shape."""
    ledger = TokenLedger()
    ledger.add_beside(used)
    return ledger.totals()


def ledger_for(agent: Any) -> TokenLedger:
    """Return ``agent``'s ledger, seeded from its current session store."""
    ledger = getattr(agent, "_token_ledger", None)
    if not isinstance(ledger, TokenLedger):
        ledger = TokenLedger()
        try:
            agent._token_ledger = ledger
        except AttributeError:
            pass
    config = getattr(agent, "config", None)
    namespace = getattr(config, "name", "")
    if isinstance(namespace, str) and namespace:
        store = getattr(agent, "session_store", None)
        ledger.seed(store, namespace, getattr(agent, "llm", None))
    return ledger


def token_snapshot(agent: Any) -> dict[str, Any]:
    """Return ``{"token_usage": {...}, "context_tokens": n}`` for ``agent``."""
    if agent is None:
        return {"token_usage": empty_token_usage(), "context_tokens": 0}
    ledger = ledger_for(agent)
    return {"token_usage": ledger.totals(), "context_tokens": ledger.context_tokens}


async def whole_cost(agent: Any) -> dict[str, float]:
    """What ``agent`` and its sub-agents cost in this session, also before a resume.

    What a forked session took over from the other one is not in it.
    """
    ledger = ledger_for(agent)
    children, store = ledger.children, getattr(agent, "session_store", None)
    if store is not None and not children.is_whole:
        try:
            events = await store.run(store.subagent_events, agent.config.name)
        except Exception as exc:  # noqa: BLE001 - what is known still counts
            logger.warning(
                "What earlier sub-agents cost could not be read",
                agent_name=agent.config.name,
                error=str(exc),
            )
            events = []
        # What was there before a fork or a bud was spent by another one.
        since = ledger.forked_at
        children.take_saved(
            e
            for e in events
            if (e.get("ts") or 0) >= since and not e.get("inherited_from")
        )
    total = children.total()
    add_cost(total, ledger.own_cost())
    return total


def count_beside(agent: Any, used: dict[str, Any]) -> dict[str, Any]:
    """Count what ``agent`` spent beside its conversation; gives the new totals."""
    if agent is None:
        return {}
    checker = getattr(agent, "_termination_checker", None)
    if checker is not None:
        checker.count_tokens(used)
    ledger = ledger_for(agent)
    ledger.add_beside(used)
    return {"totals": ledger.totals(), "context_tokens": ledger.context_tokens}


def reset_context_tokens(agent: Any) -> None:
    """Zero ``agent``'s context fill after its conversation was rewritten."""
    if agent is not None:
        ledger_for(agent).reset_context()


def model_context_window(agent: Any) -> int | None:
    """The preset's known window size for ``agent``'s chat model, or ``None``."""
    llm = getattr(agent, "llm", None)
    value = getattr(llm, "_profile_context_window", None)
    return value if type(value) is int and value > 0 else None


def context_window(agent: Any) -> tuple[int, int]:
    """Return ``(max_context, compact_threshold)`` for ``agent``.

    ``max_context`` is the chat model's window, falling back to the compaction
    window. ``compact_threshold`` is the prompt size at which auto-compaction
    actually fires, or 0 without compaction.
    """
    cfg = getattr(getattr(agent, "compact_manager", None), "config", None)
    compact_max = _as_int(getattr(cfg, "max_tokens", 0))
    llm = getattr(agent, "llm", None)
    max_context = room_of(llm).tokens or compact_max
    compact_at = _as_int(getattr(cfg, "starts_at", 0)) if compact_max else 0
    return max_context, compact_at


def context_figures(agent: Any) -> dict[str, Any]:
    """The context sizes of ``agent`` that its status and its frames carry.

    ``context_limit`` is what its conversation is measured against: the length it is
    kept to, else ``max_context``. ``context_length`` is the length that its host keeps
    it to with every model, 0 for all that one holds, None without such a host.
    ``given`` tells what it gets of files, see :func:`given_rules`.
    """
    max_context, compact_at = context_window(agent)
    cfg = getattr(getattr(agent, "compact_manager", None), "config", None)
    kept = _as_int(getattr(cfg, "kept_to", 0)) if compact_at else 0
    return {
        "max_context": max_context,
        "context_window": model_context_window(agent),
        "compact_threshold": compact_at,
        "context_limit": min(kept or max_context, max_context),
        "context_length": getattr(agent, "conversation_length", None),
        "given": given_rules(agent),
    }
