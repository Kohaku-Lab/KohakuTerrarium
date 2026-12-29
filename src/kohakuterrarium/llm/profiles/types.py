import math
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any

from kohakuterrarium.llm.dialect import validate_api_dialect
from kohakuterrarium.llm.profiles.context import (
    CONTEXT_SELECTION_KEY,
    context_aliases,
    fold_legacy_context,
)

# What a model may take beside text, in the order in which it is shown.
TAKES = ("image", "audio", "video")
# The parts of a price, dollars for a million tokens; the first two are always there.
PRICE_PARTS = ("input", "output", "cached", "cache_write")
_LEGACY_BACKEND_TYPES = {"openai", "codex", "codex-oauth", "anthropic"}


def _window(value: Any) -> int | None:
    """A stored ``context_window``, or ``None`` when absent or malformed."""
    return value if type(value) is int and value > 0 else None


def _flag(value: Any) -> bool | None:
    """A stored yes or no, or ``None`` when absent or malformed."""
    return value if isinstance(value, bool) else None


def _takes(value: Any) -> list[str] | None:
    """A stored list of kinds in their order, or ``None`` when absent or malformed."""
    return [k for k in TAKES if k in value] if isinstance(value, list) else None


def _amount(value: Any) -> bool:
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    return is_number and math.isfinite(value) and value >= 0


def price_in(value: Any) -> dict[str, float] | None:
    """A stored price in ``PRICE_PARTS``, or ``None`` when absent or malformed."""
    if not isinstance(value, dict):
        return None
    given = {k: value[k] for k in PRICE_PARTS if value.get(k) is not None}
    if not {"input", "output"} <= given.keys() or not all(map(_amount, given.values())):
        return None
    return given


def _is_codex_identity(backend_type: str, provider_name: str) -> bool:
    """Whether a backend uses the Codex transport and the Codex provider identity."""
    return backend_type == "codex" and provider_name == "codex"


@dataclass
class LLMBackend:
    """Provider transport and native-tool compatibility configuration."""

    name: str
    backend_type: str
    base_url: str = ""
    api_key_env: str = ""
    provider_name: str = ""
    # ``None`` (Codex identity with the key omitted) inherits the built-in Codex tools.
    provider_native_tools: list[str] | None = field(default_factory=list)
    api_dialect: str | None = None
    # Whether requests beside each other are fine; ``None``: yes, unless the
    # endpoint is on this machine or a private network.
    parallel: bool | None = None
    # Whether a subscription pays for the tokens; ``None``: as the provider is known.
    subscription: bool | None = None

    def __post_init__(self) -> None:
        self.api_dialect = validate_api_dialect(
            self.api_dialect, self.backend_type or "openai"
        )

    def edited(
        self, backend_type: str, base_url: str, api_key_env: str
    ) -> "LLMBackend":
        """This provider with what a short form asks for; the rest stays.

        Another kind of backend starts anew: the rest was meant for the old one.
        """
        shown = {"base_url": base_url, "api_key_env": api_key_env}
        if backend_type != self.backend_type:
            return LLMBackend(self.name, backend_type, **shown)
        return replace(self, **shown)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"backend_type": self.backend_type}
        api_dialect = validate_api_dialect(
            self.api_dialect, self.backend_type or "openai"
        )
        if api_dialect is not None:
            data["api_dialect"] = api_dialect
        if self.base_url:
            data["base_url"] = self.base_url
        if self.api_key_env:
            data["api_key_env"] = self.api_key_env
        if self.provider_name:
            data["provider_name"] = self.provider_name
        if self.provider_native_tools or (
            self.provider_native_tools is not None
            and _is_codex_identity(self.backend_type, self.provider_name)
        ):
            data["provider_native_tools"] = list(self.provider_native_tools)
        if self.parallel is not None:
            data["parallel"] = self.parallel
        if self.subscription is not None:
            data["subscription"] = self.subscription
        return data

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any]) -> "LLMBackend":
        backend_type = data.get("backend_type") or data.get("provider", "openai")
        provider_name = data.get("provider_name", "")
        native_tools = data.get("provider_native_tools")
        if native_tools is None and _is_codex_identity(backend_type, provider_name):
            tools = None
        else:
            if not isinstance(native_tools, list):
                native_tools = []
            tools = [str(tool) for tool in native_tools if tool]
        return cls(
            name=name,
            backend_type=backend_type,
            base_url=data.get("base_url", ""),
            api_key_env=data.get("api_key_env", ""),
            provider_name=provider_name,
            provider_native_tools=tools,
            api_dialect=data.get("api_dialect"),
            parallel=_flag(data.get("parallel")),
            subscription=_flag(data.get("subscription")),
        )


@dataclass
class LLMPreset:
    """Named model preset that resolves through a provider profile."""

    name: str
    model: str
    provider: str = ""
    max_context: int = 256000
    max_output: int = 65536
    temperature: float | None = None
    reasoning_effort: str = ""
    service_tier: str = ""
    extra_body: dict[str, Any] = field(default_factory=dict)
    retry_policy: dict[str, Any] | None = None
    provider_native_tools: list[str] | None = None
    variation_groups: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    # Known size of the model's window; informational, never caps max_context.
    context_window: int | None = None
    # ``context=<name>`` selections that are not plain sizes, as token counts.
    context_aliases: dict[str, int] = field(default_factory=dict)
    # Groups, window and aliases as given, when a legacy context group was folded.
    folded_from: tuple[Any, int | None, dict[str, int]] | None = field(
        default=None, repr=False, compare=False
    )
    api_dialect: str | None = None
    # A small model for work beside a creature; ``None`` says nothing about it.
    background: bool | None = None
    # Which of ``TAKES`` the model takes beside text; ``None``: KT finds out.
    takes: list[str] | None = None
    # What the user pays, in ``PRICE_PARTS``; ``None``: the price that KT knows holds.
    price: dict[str, float] | None = None
    # What a changed built-in model differs in, as stored; ``None`` for a whole preset.
    changes: dict[str, Any] | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.api_dialect = validate_api_dialect(self.api_dialect)
        folded = fold_legacy_context(
            self.variation_groups, self.context_window, self.context_aliases
        )
        if folded is None:
            return
        self.folded_from = (
            deepcopy(self.variation_groups),
            self.context_window,
            dict(self.context_aliases),
        )
        self.variation_groups, self.context_window, self.context_aliases = folded

    def inherit_context_fold(self, previous: "LLMPreset | None") -> None:
        """Keep the aliases and stored group of the preset this one edits."""
        if previous is None:
            return
        self.context_aliases = {**previous.context_aliases, **self.context_aliases}
        if self.folded_from is None:
            self.folded_from = previous.folded_from

    def to_stored_dict(self) -> dict[str, Any]:
        """What the profile file holds: differences, or ``to_dict`` with a folded
        legacy group as written while unchanged."""
        if self.changes is not None:
            return deepcopy(self.changes)
        data = self.to_dict()
        if self.folded_from is None:
            return data
        groups, window, aliases = self.folded_from
        refolded = replace(
            self,
            variation_groups=deepcopy(groups),
            context_window=self.context_window,
            context_aliases=dict(aliases),
            folded_from=None,
        )
        if refolded != self:
            return data
        data["variation_groups"] = deepcopy(groups)
        data.pop("context_aliases", None)
        if aliases:
            data["context_aliases"] = dict(aliases)
        derived = max(
            patch["max_context"] for patch in groups[CONTEXT_SELECTION_KEY].values()
        )
        if window is None and self.context_window == derived:
            data.pop("context_window", None)
        return data

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "model": self.model,
            "max_context": self.max_context,
            "max_output": self.max_output,
        }
        if self.context_window is not None:
            data["context_window"] = self.context_window
        api_dialect = validate_api_dialect(self.api_dialect)
        if api_dialect is not None:
            data["api_dialect"] = api_dialect
        if self.context_aliases:
            data["context_aliases"] = dict(self.context_aliases)
        if self.provider:
            data["provider"] = self.provider
        if self.temperature is not None:
            data["temperature"] = self.temperature
        if self.reasoning_effort:
            data["reasoning_effort"] = self.reasoning_effort
        if self.service_tier:
            data["service_tier"] = self.service_tier
        if self.extra_body:
            data["extra_body"] = self.extra_body
        if self.retry_policy:
            data["retry_policy"] = self.retry_policy
        if self.provider_native_tools is not None:
            data["provider_native_tools"] = list(self.provider_native_tools)
        if self.variation_groups:
            data["variation_groups"] = self.variation_groups
        if self.background is not None:
            data["background"] = self.background
        if self.takes is not None:
            data["takes"] = list(self.takes)
        if self.price is not None:
            data["price"] = dict(self.price)
        return data

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any]) -> "LLMPreset":
        provider = data.get("provider", "") or data.get("backend", "")
        native_tools = data.get("provider_native_tools")
        if native_tools is not None and not isinstance(native_tools, list):
            native_tools = None
        return cls(
            name=name,
            model=data.get("model", ""),
            provider=provider,
            max_context=data.get("max_context", 256000),
            max_output=data.get("max_output", 65536),
            temperature=data.get("temperature"),
            reasoning_effort=data.get("reasoning_effort", ""),
            service_tier=data.get("service_tier", ""),
            extra_body=data.get("extra_body", {}),
            retry_policy=data.get("retry_policy"),
            provider_native_tools=(
                [str(tool) for tool in native_tools if tool]
                if native_tools is not None
                else None
            ),
            variation_groups=data.get("variation_groups", {}) or {},
            context_window=_window(data.get("context_window")),
            api_dialect=data.get("api_dialect"),
            context_aliases=context_aliases(data.get("context_aliases")),
            background=_flag(data.get("background")),
            takes=_takes(data.get("takes")),
            price=price_in(data.get("price")),
        )


@dataclass(frozen=True, slots=True)
class ModelIdentity:
    """Read-only model selection; None means the corresponding fact is unknown."""

    provider: str | None = None
    provider_name: str | None = None
    preset: str | None = None
    model: str | None = None
    selected_variations: Mapping[str, str] | None = None

    def __post_init__(self) -> None:
        if self.selected_variations is not None:
            selections = MappingProxyType(dict(self.selected_variations))
            object.__setattr__(self, "selected_variations", selections)

    @classmethod
    def from_profile(cls, profile: "LLMProfile") -> "ModelIdentity":
        """Capture the resolved selection when a provider or handle is built."""
        return cls(
            provider=profile.provider or None,
            provider_name=profile.backend_provider_name or None,
            preset=profile.name or None,
            model=profile.model or None,
            selected_variations=profile.selected_variations,
        )

    def with_model(self, model: str) -> "ModelIdentity":
        """The same provider with a raw model id, which no preset describes."""
        return replace(self, preset=None, model=model, selected_variations=None)


def model_identity_for(llm: object) -> ModelIdentity:
    """Read the captured selection or just the model for unprofiled clients."""
    identity = getattr(llm, "_model_identity", None)
    if isinstance(identity, ModelIdentity):
        return identity
    model = getattr(llm, "model", None)
    if not isinstance(model, str) or not model:
        model = getattr(getattr(llm, "config", None), "model", None)
    return ModelIdentity(model=model if isinstance(model, str) and model else None)


@dataclass
class LLMProfile:
    """Resolved model, transport, variation, and native-tool runtime settings."""

    name: str
    model: str
    provider: str = ""
    backend_type: str = ""
    max_context: int = 256000
    max_output: int = 65536
    base_url: str = ""
    api_key_env: str = ""
    temperature: float | None = None
    reasoning_effort: str = ""
    service_tier: str = ""
    extra_body: dict[str, Any] = field(default_factory=dict)
    retry_policy: dict[str, Any] | None = None
    selected_variations: dict[str, str] = field(default_factory=dict)
    backend_provider_name: str = ""
    backend_native_tools: list[str] = field(default_factory=list)
    context_window: int | None = None
    api_dialect: str | None = None
    backend_api_dialect: str | None = None
    takes: list[str] | None = None
    # The ``max_output`` that a person set, for a backend that sends no other; else None.
    output_limit: int | None = None

    def __post_init__(self) -> None:
        self.api_dialect = validate_api_dialect(
            self.api_dialect, self.backend_type or "openai"
        )

        self.backend_api_dialect = validate_api_dialect(
            self.backend_api_dialect, self.backend_type or "openai"
        )

    @property
    def selected_api_dialect(self) -> str | None:
        """Return the preset override or the backend override, without URL inference."""
        backend_type = self.backend_type or "openai"
        preset = validate_api_dialect(self.api_dialect, backend_type)
        backend = validate_api_dialect(self.backend_api_dialect, backend_type)
        return preset if preset is not None else backend

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any]) -> "LLMProfile":
        provider = data.get("provider", "") or data.get("backend", "")
        backend_type = data.get("backend_type", "")
        if provider in _LEGACY_BACKEND_TYPES and not backend_type:
            backend_type = provider
            provider = ""
        native_tools = data.get("backend_native_tools") or []
        if not isinstance(native_tools, list):
            native_tools = []
        return cls(
            name=name,
            model=data.get("model", ""),
            provider=provider,
            backend_type=backend_type,
            max_context=data.get("max_context", 256000),
            max_output=data.get("max_output", 65536),
            base_url=data.get("base_url", ""),
            api_key_env=data.get("api_key_env", ""),
            temperature=data.get("temperature"),
            reasoning_effort=data.get("reasoning_effort", ""),
            service_tier=data.get("service_tier", ""),
            extra_body=data.get("extra_body", {}),
            retry_policy=data.get("retry_policy"),
            selected_variations=data.get("selected_variations", {}) or {},
            backend_provider_name=data.get("backend_provider_name", ""),
            backend_native_tools=[str(tool) for tool in native_tools if tool],
            context_window=_window(data.get("context_window")),
            api_dialect=data.get("api_dialect"),
            backend_api_dialect=data.get("backend_api_dialect"),
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "model": self.model,
            "max_context": self.max_context,
            "max_output": self.max_output,
        }
        if self.context_window is not None:
            data["context_window"] = self.context_window
        api_dialect = validate_api_dialect(
            self.api_dialect, self.backend_type or "openai"
        )
        if api_dialect is not None:
            data["api_dialect"] = api_dialect
        backend_api_dialect = validate_api_dialect(
            self.backend_api_dialect, self.backend_type or "openai"
        )
        if backend_api_dialect is not None:
            data["backend_api_dialect"] = backend_api_dialect
        if self.provider:
            data["provider"] = self.provider
        if self.backend_type:
            data["backend_type"] = self.backend_type
        if self.base_url:
            data["base_url"] = self.base_url
        if self.api_key_env:
            data["api_key_env"] = self.api_key_env
        if self.temperature is not None:
            data["temperature"] = self.temperature
        if self.reasoning_effort:
            data["reasoning_effort"] = self.reasoning_effort
        if self.service_tier:
            data["service_tier"] = self.service_tier
        if self.extra_body:
            data["extra_body"] = self.extra_body
        if self.retry_policy:
            data["retry_policy"] = self.retry_policy
        if self.selected_variations:
            data["selected_variations"] = self.selected_variations
        return data
