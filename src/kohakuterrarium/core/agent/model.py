"""Agent LLM-profile switching + canonical-identifier helpers.

Provide model switching and canonical LLM identifiers for agents.
"""

from typing import Any
from uuid import uuid4

from kohakuterrarium.bootstrap.llm import create_llm_from_profile_name
from kohakuterrarium.core.agent.turn.budget_recovery import attach_recovery_hooks
from kohakuterrarium.core.agent.history.selection import persist_model_selection
from kohakuterrarium.core.agent.observability import shown_name
from kohakuterrarium.core.tools.provider_tools import sync_provider_tools
from kohakuterrarium.core.token_ledger import context_window, model_context_window
from kohakuterrarium.external.access import check_model_selection
from kohakuterrarium.llm.profiles.resolve import (
    profile_to_identifier,
    resolve_controller_llm,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class AgentModelMixin:
    """Switch an agent's model and report its canonical identifier."""

    # These annotations describe state supplied by ``Agent.__init__``. A stub
    # for ``_build_compact_llm`` would shadow ``AgentCompactMixin`` through MRO.
    llm: Any
    controller: Any
    compact_manager: Any
    output_router: Any
    config: Any
    session_store: Any
    _llm_selector: str | None
    _llm_identifier: str

    def _init_model_state(self, llm: Any) -> None:
        # A chat without a SessionStore still owns one routing ID across switches.
        self._ephemeral_model_session_id = uuid4().hex
        # Raw llm= argument (instance | selector string | profile | None).
        self._llm_spec = llm
        # Selector string, when one was given — feeds llm_identifier()
        # and compact-LLM resolution.  Instance injections leave it None.
        self._llm_selector = llm if isinstance(llm, str) else None
        # Canonical provider/name[@variations] id; lazy via llm_identifier().
        self._llm_identifier = ""

    def _bind_model_session(self, provider: Any) -> str:
        """Bind the main provider to this chat, including after a model switch."""
        session_id = ""
        if self.session_store is not None:
            try:
                session_id = self.session_store.meta.get("session_id", "")
            except Exception:
                logger.warning(
                    "Failed to read session ID for model routing", exc_info=True
                )
        if session_id and hasattr(provider, "prompt_cache_key"):
            provider.prompt_cache_key = session_id
        elif bind_ephemeral := getattr(provider, "bind_ephemeral_session", None):
            bind_ephemeral(self._ephemeral_model_session_id)
        return session_id

    def switch_model(self, profile_name: str) -> str:
        """Switch the LLM provider to a different model profile.

        Args:
            profile_name: Canonical selector — ``provider/name[@group=option,...]``.
                Bare names are also accepted but will fail on ambiguity
                if the name exists under multiple providers.

        Returns:
            The canonical ``provider/name[@variations]`` identifier —
            the same string the pickers emit, so a round-trip
            ``switch_model(picker_output) == picker_output`` is safe.

        Raises:
            ModelSelectionRestrictedError: A backend flag forbids this selection.
            ExternalBackendBindingError: The profile's backend runs its own creature.
        """
        profile = resolve_controller_llm({}, llm=profile_name)
        if profile is None:
            raise ValueError(f"Model profile not found: {profile_name}")
        check_model_selection(self, profile)
        new_llm = create_llm_from_profile_name(profile_name)
        identifier = profile_to_identifier(profile)
        session_id = self._bind_model_session(new_llm)

        retired = getattr(self, "_retired_llms", None)
        if retired is None:
            retired = self._retired_llms = []
        retired.append(self.llm)
        if self.compact_manager:
            retired.append(self.compact_manager._llm)

        self._llm_selector = profile_name
        self._llm_identifier = identifier
        self.llm = new_llm
        self.controller.llm = new_llm
        sync_provider_tools(self)
        # A fresh provider needs the boot provider's recovery sync, or a drop or
        # repair after the switch leaves the controller holding refused content.
        attach_recovery_hooks(self, new_llm)
        # Sub-agents resolve their LLM from the manager's ``llm`` at spawn
        # time — ``resolve_llm(self.subagent_manager.llm, config)`` for
        # task sub-agents, and ``llm=self.llm`` directly for interactive
        # ones. Without this propagation a sub-agent dispatched AFTER a
        # model switch still runs on the model the agent booted with.
        subagent_manager = getattr(self, "subagent_manager", None)
        if subagent_manager is not None:
            subagent_manager.llm = new_llm
        if self.compact_manager:
            compact_llm = self._build_compact_llm(self.compact_manager.config)
            self.compact_manager._llm = compact_llm
            context_source = compact_llm if compact_llm is not self.llm else new_llm
            new_max = getattr(context_source, "_profile_max_context", 0)
            if new_max:
                self.compact_manager.config.max_tokens = new_max
            self._wire_overflow_rescue()

        model_name = getattr(new_llm, "model", profile_name)
        logger.info(
            "Model switched",
            agent_name=self.config.name,
            profile=profile_name,
            identifier=identifier,
            model=model_name,
        )

        # Persist the canonical identifier (not the raw user input) so a
        # resume can restore it — a bare alias the user typed may become
        # ambiguous later, while ``provider/name[@variations]`` round-trips
        # safely. Best-effort: persist_model_selection swallows failures
        # (a detached agent has no store and simply skips).
        persist_model_selection(self, identifier)

        # ``llm_name`` in the session_info metadata now carries the full
        # ``provider/name@variations`` form so every display surface can
        # show it verbatim.
        new_max, compact_at = context_window(self)
        self.output_router.notify_activity(
            "session_info",
            f"Model switched to {identifier}",
            metadata={
                "model": model_name,
                "llm_name": identifier,
                "agent_name": shown_name(self),
                "session_id": session_id,
                "max_context": new_max,
                "context_window": model_context_window(self),
                "compact_threshold": compact_at,
            },
        )
        return identifier

    def llm_identifier(self) -> str:
        """Return the canonical ``provider/name[@variations]`` for the
        currently-bound LLM profile.

        Populated on every :meth:`switch_model` call. On startup the
        agent goes through the bootstrap path instead, so first access
        resolves from config and caches the result — the banner,
        ``/model`` command, and frontend pill all see the identifier
        the user can paste back into ``/model``.
        """
        if self._llm_identifier:
            return self._llm_identifier
        controller_data: dict[str, Any] = {
            "llm": self._llm_selector or self.config.llm_profile or None,
            "model": self.config.model,
            "provider": self.config.provider,
            "variation_selections": dict(self.config.variation_selections or {}),
        }
        controller_data = {k: v for k, v in controller_data.items() if v}
        profile = resolve_controller_llm(controller_data)
        if profile is None:
            self._llm_identifier = getattr(self.llm, "model", "")
        else:
            self._llm_identifier = profile_to_identifier(profile)
        return self._llm_identifier
