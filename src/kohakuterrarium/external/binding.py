"""Resolve which creature class a config + model selection builds.

``Agent(config, llm=...)`` asks :func:`bound_creature_class` before it
allocates the instance: a model of a backend bound to an external creature
class builds that class instead of a plain ``Agent``. A creature out of a session
is built with :func:`model_of_saved`, so that it stays what it was.
"""

from collections.abc import Callable, Mapping
from typing import Any

from kohakuterrarium.bootstrap.llm import (
    _extract_controller_data,
    config_names_llm,
    picked_model,
)
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.settings import (
    MODEL_SELECTION_STATE_KEY,
    STARTED_WITH_STATE_KEY,
)
from kohakuterrarium.errors import ExternalBackendBindingError
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.profiles.backend_registry import (
    any_bound_backend,
    bound_backend,
    load_creature_class,
)
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import LLMProfile, resolve_controller_llm
from kohakuterrarium.session.store.records.harness import HARNESS_STATE_SUFFIX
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


def saved_picks(config: AgentConfig, state: Mapping[str, Any], name: str) -> list[str]:
    """The models chosen for the saved creature ``name``, the last choice first.

    ``state`` is that of its session. What ``config`` names itself is no choice.
    """
    rows = (MODEL_SELECTION_STATE_KEY, STARTED_WITH_STATE_KEY)
    found = [str(state.get(f"{name}:{row}") or "") for row in rows]
    if config.llm_profile in found:
        found = found[: found.index(config.llm_profile)]
    return [one for one in found if one]


def model_of_saved(
    config: AgentConfig,
    state: Mapping[str, Any],
    name: str,
    ran_on: Callable[[], list[str]],
) -> str | None:
    """The model that the saved creature ``name`` has to be built with, so that one of
    KT stays one and one that a program runs stays with that program.

    None where ``config`` or the default model gives the same kind of creature; the
    model chosen for it is then restored with the rest. ``ran_on`` tells what it ran on,
    the last first, for one that followed the default model.
    """
    by_program = state.get(f"{name}:{HARNESS_STATE_SUFFIX}") is not None
    if not any_bound_backend() and not by_program:
        return None
    given, picks = kind_of(config), saved_picks(config, state, name)
    if (pick := _first_known(config, picks)) is not None:
        return pick if kind_of(config, pick) != given else None
    if config_names_llm(config):
        return None
    models = ran_on()
    if not by_program:
        # Without a conversation of a program, one that ever ran on KT is of KT.
        models = sorted(models, key=_kind_of_name)
    if (last := _first_known(config, models)) is not None:
        return last if kind_of(config, last) != given else None
    gone = next(iter([*picks, *models]), "")
    was = _kind_of_name(gone) or (_GONE if by_program else "")
    if not gone or was == given:
        return None
    return _any_model_of(gone.partition("/")[0]) if was not in ("", _GONE) else gone


# The program of a creature whose package is not installed.
_GONE = "(gone)"


def kind_of(config: AgentConfig, selector: str | None = None) -> str:
    """What runs a creature with this model: the class of a package, empty for KT."""
    profile = selected_profile(config, selector)
    bound = bound_backend(profile.backend_type) if profile is not None else None
    return bound.creature_class if bound is not None else ""


def _kind_of_name(selector: str) -> str:
    """:func:`kind_of` for a model that may be gone, told by its provider."""
    backend = load_backends().get(selector.partition("/")[0])
    bound = bound_backend(backend.backend_type) if backend is not None else None
    return bound.creature_class if bound is not None else ""


def _first_known(config: AgentConfig, selectors: list[str]) -> str | None:
    known = (one for one in selectors if selected_profile(config, one) is not None)
    return next(known, None)


def _any_model_of(provider: str) -> str | None:
    names = (name for owner, name in get_all_presets() if owner == provider)
    return next((f"{provider}/{name}" for name in names), None)


def backend_binds_class(backend_type: str, cls: type) -> bool:
    """Whether ``backend_type`` is bound to exactly ``cls``."""
    if bound_backend(backend_type) is None:
        return False
    try:
        return load_creature_class(backend_type) is cls
    except Exception:
        return False
