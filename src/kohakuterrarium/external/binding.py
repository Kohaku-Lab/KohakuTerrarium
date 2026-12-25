"""Resolve which creature class a config + model selection builds.

``Agent(config, llm=...)`` asks :func:`bound_creature_class` before it
allocates the instance: a model of a backend bound to an external creature
class builds that class instead of a plain ``Agent``.
"""

from typing import Any

from kohakuterrarium.bootstrap.llm import _extract_controller_data, picked_model
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import ExternalBackendBindingError
from kohakuterrarium.llm.profiles.backend_registry import (
    any_bound_backend,
    bound_backend,
    load_creature_class,
)
from kohakuterrarium.llm.profiles.resolve import LLMProfile, resolve_controller_llm
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def selected_profile(config: AgentConfig, llm: Any = None) -> LLMProfile | None:
    """The profile ``llm`` (or, when ``None``, the config) selects; ``None`` if unresolved.

    A provider instance selects no profile, except an external model handle,
    which carries the profile it was built from.
    """
    if isinstance(llm, LLMProfile):
        return llm
    if llm is not None and not isinstance(llm, str):
        profile = getattr(llm, "profile", None)
        return profile if isinstance(profile, LLMProfile) else None
    try:
        return resolve_controller_llm(
            _extract_controller_data(config), llm or picked_model(config)
        )
    except (ValueError, RuntimeError) as exc:
        logger.debug("Model selection did not resolve", error=str(exc))
        return None


def bound_creature_class(config: AgentConfig, llm: Any = None) -> type | None:
    """The external creature class the selected model is bound to, or ``None``.

    Raises:
        ExternalBackendBindingError: The bound class cannot be imported.
    """
    if not any_bound_backend():
        return None
    profile = selected_profile(config, llm)
    if profile is None or bound_backend(profile.backend_type) is None:
        return None
    try:
        return load_creature_class(profile.backend_type)
    except Exception as exc:
        raise ExternalBackendBindingError(str(exc)) from exc


def backend_binds_class(backend_type: str, cls: type) -> bool:
    """Whether ``backend_type`` is bound to exactly ``cls``."""
    if bound_backend(backend_type) is None:
        return False
    try:
        return load_creature_class(backend_type) is cls
    except Exception:
        return False
