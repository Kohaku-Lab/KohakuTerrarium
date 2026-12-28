"""Choose the model passed to a spawned child creature."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.external.handle import ExternalModelHandle
from kohakuterrarium.llm.base import fork_llm
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.llm.presets.store import get_child_models
from kohakuterrarium.llm.profiles.resolve import resolve_controller_llm
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.llm.presets.usable import UsableModel

model_refusal = deferred("kohakuterrarium.llm.presets.usable:model_refusal")
usable_models = deferred("kohakuterrarium.llm.presets.usable:usable_models")
logger = get_logger(__name__)

_INHERIT_CALLER = frozenset({"default", "inherit", "parent"})
_USE_CHILD_TABLE = frozenset({"", "child-default", "child_default"})
_GLOBAL_CHILD_KEY = "default"
_WHERE_LISTED = (
    "Nothing was started; group_status with models='all' lists what can be used."
)
# Sources where somebody chose the model for this very child.
_PICKED = frozenset({"explicit", "child_models"})


@dataclass(frozen=True)
class ChildModelChoice:
    """The requested selector, actual selector, and why it was chosen."""

    selector: str
    source: str
    requested: str = ""
    matched_key: str = ""
    fallback_from: str = ""
    fallback_reason: str = ""


def choose_child_model(
    config: AgentConfig,
    *,
    explicit: str | None,
    caller: str | None,
    child_models: dict[str, str],
    resolves: Callable[[str], bool],
) -> ChildModelChoice:
    """Apply child model precedence.

    The user table overrides a model written in the creature config. An
    explicit spawn argument still wins. An unresolvable table entry falls
    back to the caller, then to the global default, without failing the spawn.
    """
    requested = (explicit or "").strip()
    if requested:
        return ChildModelChoice(requested, "explicit")

    configured = (config.llm_profile or config.model or "").strip()
    concrete = _is_concrete(configured)
    table_selector = _matching_selector(config, child_models, allow_global=not concrete)
    if table_selector:
        key, selector = table_selector
        source = "child_default" if key == _GLOBAL_CHILD_KEY else "child_models"
        if resolves(selector):
            return ChildModelChoice(selector, source, selector, key)
        logger.warning(
            "Child model selector is unavailable; falling back",
            selector=selector,
            matched_key=key,
            caller=caller or "",
        )
        choice = _caller_or_global(caller)
        return ChildModelChoice(
            choice.selector,
            choice.source,
            selector,
            key,
            selector,
            "selector_unavailable",
        )

    lowered = configured.lower()
    if lowered in _INHERIT_CALLER:
        return _caller_or_global(caller)
    if configured and lowered not in _USE_CHILD_TABLE:
        return ChildModelChoice("", "config")
    return _caller_or_global(caller)


def names_own_model(config: AgentConfig) -> bool:
    """Whether the config names a model, not one of the words for another's."""
    return _is_concrete((config.llm_profile or config.model or "").strip())


def _is_concrete(configured: str) -> bool:
    return (
        bool(configured)
        and configured.lower() not in _INHERIT_CALLER | _USE_CHILD_TABLE
    )


def _matching_selector(
    config: AgentConfig, child_models: dict[str, str], *, allow_global: bool
) -> tuple[str, str] | None:
    for ref in config.package_config_refs:
        selector = child_models.get(ref, "").strip()
        if selector:
            return ref, selector
    if not allow_global:
        return None
    selector = child_models.get(_GLOBAL_CHILD_KEY, "").strip()
    if selector:
        return _GLOBAL_CHILD_KEY, selector
    return None


def _caller_or_global(caller: str | None) -> ChildModelChoice:
    if caller:
        return ChildModelChoice(caller, "caller")
    return ChildModelChoice("", "default_model")


def selector_resolves(selector: str) -> bool:
    """Return whether a selector names a known profile."""
    try:
        return resolve_controller_llm({}, llm=selector) is not None
    except ValueError:
        return False


def spawn_model_refusal(
    selector: str, usable: "Iterable[UsableModel] | None" = None, *, machine: str = ""
) -> str:
    """Why no child can start with the model ``selector``, or empty (blocking).

    ``usable`` are the models of ``machine``; without them those of this one count.
    """
    known = usable_models() if usable is None else usable
    refused = model_refusal(selector, known, machine=machine)
    return f"{refused} {_WHERE_LISTED}" if refused else ""


@dataclass(frozen=True)
class CallerModel:
    """The model of a spawning creature, which its child inherits."""

    # The selector or, for a model without one, what it is called; None without a model.
    name: str | None = None
    # The model itself, when no selector stands for it.
    live: Any = None

    @property
    def selector(self) -> str | None:
        """What stands for the model on another machine too."""
        return self.name if self.live is None else None


def own_selector(agent: Any) -> str:
    """What the model of ``agent`` is called, empty for one without a name."""
    get_ident = getattr(agent, "llm_identifier", None)
    return (get_ident() if callable(get_ident) else "") or ""


def caller_model(agent: Any) -> CallerModel:
    """The model of ``agent``: its selector, else the model itself."""
    name = own_selector(agent)
    llm = getattr(agent, "llm", None)
    no_model = isinstance(llm, (DeferredLLMProvider, ExternalModelHandle))
    built_from = name if no_model else getattr(llm, "_llm_identifier", name)
    given = getattr(agent, "_llm_is_given", False)
    if not given and built_from and selector_resolves(built_from):
        return CallerModel(built_from)
    if no_model or not callable(getattr(llm, "chat", None)):
        return CallerModel()
    return CallerModel(name or "inherited", fork_llm(llm))


def resolve_spawn_model(
    config: AgentConfig,
    explicit: str | None,
    caller: str | None,
    *,
    child_models: dict[str, str] | None = None,
) -> ChildModelChoice:
    """Resolve a child model with the caller's overrides on the user table."""
    return choose_child_model(
        config,
        explicit=explicit,
        caller=caller,
        child_models=get_child_models() | (child_models or {}),
        resolves=selector_resolves,
    )


def spawn_llm_args(
    choice: ChildModelChoice, caller: str | None, live: Any = None
) -> dict[str, Any]:
    """Translate a choice into the existing add_creature model arguments.

    ``live`` is the caller's model itself, when no selector stands for it.
    """
    if live is not None and choice.source == "caller":
        return {"llm": live, "fallback_llm": None}
    if choice.source == "config":
        return {"llm": None, "fallback_llm": caller}
    if choice.source == "default_model":
        return {"llm": None, "fallback_llm": None}
    if choice.source not in _PICKED:
        return {"llm": None, "fallback_llm": choice.selector or caller}
    return {"llm": choice.selector or None, "fallback_llm": caller}


def spawn_config(config_ref: str, loaded, choice: ChildModelChoice):
    """Pass a path, unless the model that the config names must not be used."""
    if choice.source != "default_model" and not choice.fallback_from:
        return config_ref
    loaded.llm_profile = ""
    loaded.model = ""
    return loaded


def model_payload(choice: ChildModelChoice, runs_on: str = "") -> dict[str, str]:
    """Return the model provenance fields for a successful spawn.

    ``runs_on`` is the model of the started creature, with the options that hold.
    """
    return {
        "requested_llm": choice.requested,
        "llm": runs_on or choice.selector,
        "llm_source": choice.source,
        "matched_key": choice.matched_key,
        "llm_fallback_from": choice.fallback_from,
        "fallback_reason": choice.fallback_reason,
    }


def preview_child_model(
    config: AgentConfig,
    *,
    explicit: str | None = None,
    caller: str | None = None,
    child_models: dict[str, str] | None = None,
) -> dict[str, str]:
    """Return the model decision without spawning a creature."""
    return model_payload(
        resolve_spawn_model(config, explicit, caller, child_models=child_models)
    )
