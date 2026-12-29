"""Model identity and switching for ``ExternalCreature``.

``agent.llm`` is an :class:`ExternalModelHandle` built from the selected
profile; no provider is constructed and KT compaction stays off. A switch the
backend flags allow (``llm/profiles/access.py``) goes to ``set_model`` before the
next turn when ``model`` is declared; the subclass may still refuse it there.
"""

from typing import Any

from kohakuterrarium.bootstrap.llm import config_names_llm, stated_knobs
from kohakuterrarium.core.agent.history.selection import persist_model_selection
from kohakuterrarium.core.agent.observability import shown_name
from kohakuterrarium.core.shown_name import created_name
from kohakuterrarium.core.token_ledger import context_figures
from kohakuterrarium.errors import (
    ExternalBackendBindingError,
    ExternalCreatureUnsupportedError,
)
from kohakuterrarium.external.binding import selected_profile
from kohakuterrarium.external.handle import ExternalModelHandle
from kohakuterrarium.llm.profiles.access import check_model_selection
from kohakuterrarium.llm.profiles.backend_registry import (
    bound_backend,
    load_creature_class,
)
from kohakuterrarium.llm.profiles.resolve import (
    LLMProfile,
    profile_to_identifier,
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def model_options(profile: LLMProfile) -> dict[str, Any]:
    """The profile settings ``set_model`` receives next to the model id."""
    return {
        "identifier": profile_to_identifier(profile),
        "profile": profile.name,
        "provider": profile.provider,
        "backend_type": profile.backend_type,
        "reasoning_effort": profile.reasoning_effort,
        "service_tier": profile.service_tier,
        "temperature": profile.temperature,
        "max_output": profile.max_output,
        "max_context": profile.max_context,
        "extra_body": dict(profile.extra_body or {}),
        "variations": dict(profile.selected_variations or {}),
    }


class ExternalModelMixin:
    """Bind the creature to its backend's profile; queue switches for ``set_model``."""

    config: Any
    controller: Any
    output_router: Any
    subagent_manager: Any
    llm: Any

    def _init_external_model_state(self) -> None:
        self._pending_model: tuple[LLMProfile, ExternalModelHandle, Any] | None = None

    def _binds_this_class(self, backend_type: str) -> bool:
        if bound_backend(backend_type) is None:
            return False
        try:
            return issubclass(type(self), load_creature_class(backend_type))
        except Exception:
            return False

    def _init_llm(self) -> None:
        """Bind ``agent.llm`` to an identity handle for the selected bound profile.

        An explicit selection (``llm=`` or a model named by the config) must be
        a model of a backend bound to this class; without one, the default
        model is used only when it is such a model.
        """
        spec = getattr(self, "_llm_spec", None)
        explicit = spec is not None or config_names_llm(self.config)
        if spec is not None and not isinstance(spec, (str, LLMProfile)):
            if not isinstance(spec, ExternalModelHandle):
                raise ExternalBackendBindingError(
                    f"{type(self).__name__} is driven by an external harness; pass "
                    "a model selector of its bound backend, not a provider instance"
                )
        profile = selected_profile(self.config, spec)
        if profile is not None and not self._binds_this_class(profile.backend_type):
            if explicit:
                raise ExternalBackendBindingError(
                    f"{type(self).__name__} is driven by an external harness; "
                    f"{profile_to_identifier(profile)!r} is not a model of a "
                    "backend bound to it"
                )
            profile = None
        self.llm = ExternalModelHandle(profile, self.config.name)
        self.llm_profile = profile
        if profile is not None:
            self._llm_identifier = profile_to_identifier(profile)

    def llm_identifier(self) -> str:
        """The canonical identifier of the selected model, ``""`` when none."""
        return getattr(self.llm, "_llm_identifier", "") or ""

    def answering_model(self) -> str:
        """The canonical name of the model of the running turn, "" when unknown."""
        pending = self._pending_model
        handle = self.llm if pending is None else pending[1]
        return getattr(handle, "_llm_identifier", "") or ""

    def _init_compact_manager(self) -> None:
        self.compact_manager = None

    def _build_own_llm(self) -> Any:
        """No separate instance exists for a harness; callers fall back."""
        return self.llm

    def reload_credentials(self) -> bool:
        """The harness signs in by itself."""
        return False

    def switch_model(self, profile_name: str) -> str:
        """Switch the model; ``set_model`` receives it before the next turn.

        Raises:
            ValueError: ``profile_name`` does not resolve.
            ModelSelectionRestrictedError: A backend flag forbids this selection.
            ExternalCreatureUnsupportedError: ``model`` is not declared.
        """
        picked = resolve_controller_llm({}, llm=profile_name)
        if picked is None:
            raise unresolved_model(profile_name)
        profile = resolve_controller_llm(stated_knobs(self.config), llm=profile_name)
        identifier = profile_to_identifier(profile)
        check_model_selection(self, profile)
        if not self.supports("model"):
            raise ExternalCreatureUnsupportedError(
                f"Model switching is not supported by {self.config.name!r}"
            )
        previous = (
            self._pending_model[1:]
            if self._pending_model is not None
            else (self.llm, self._llm_selector)
        )
        handle = ExternalModelHandle(profile, created_name(self))
        self._pending_model = (profile, *previous)
        chosen = profile_to_identifier(picked)
        self._bind_handle(handle, chosen)
        persist_model_selection(self, chosen)
        logger.info(
            "External creature model switched",
            agent_name=self.config.name,
            identifier=identifier,
        )
        return identifier

    def use_own_model(self, named: str = "") -> str:
        """Only a model of its program can take the place of the one it has."""
        if not named:
            raise ExternalCreatureUnsupportedError(
                f"A program runs {self.config.name!r}; choose one of its models"
            )
        return self.switch_model(named)

    def _bind_handle(self, handle: ExternalModelHandle, selector: str | None) -> None:
        self.llm = handle
        self.llm_profile = handle.profile
        self.controller.llm = handle
        self.subagent_manager.llm = handle
        self._llm_selector = selector
        self._llm_identifier = handle._llm_identifier
        self.output_router.notify_activity(
            "session_info",
            f"Model switched to {handle._llm_identifier}",
            metadata={
                "model": handle.model,
                "llm_name": handle._llm_identifier,
                "agent_name": shown_name(self),
                "session_id": self._bind_model_session(handle),
                **context_figures(self),
            },
        )

    async def _apply_pending_model(self) -> None:
        """Hand a pending switch to ``set_model``; restore the old model if it fails."""
        pending, self._pending_model = self._pending_model, None
        if pending is None:
            return
        profile, old_handle, old_selector = pending
        try:
            await self.set_model(profile.model, model_options(profile))
        except Exception:
            self._bind_handle(old_handle, old_selector)
            if old_handle._llm_identifier:
                persist_model_selection(self, old_handle._llm_identifier)
            raise
