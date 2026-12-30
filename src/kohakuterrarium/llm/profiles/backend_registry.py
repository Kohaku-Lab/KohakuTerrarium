"""Package-provided LLM backend types declared under ``llm_backends:``.

A package entry names a provider class; its ``name`` becomes a valid
``backend_type``. An entry may also bind the backend to an external creature
class (``creature_class: "module:Class"``): selecting one of its models then
builds that creature, and the backend is never used as a model. Two optional
flags of a bound entry restrict model selection: ``exclusive_models`` (only
creatures of that class may select its models) and ``locked_creature``
(creatures of that class may select only its models). Scanning reads
manifests only; implementation modules are imported on first use by
:func:`load_backend_class` and :func:`load_creature_class`.
"""

import importlib
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.errors import (
    ConfigError,
    ExternalBackendBindingError,
    LLMNotConfiguredError,
)
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.scripted_model import scripted_models
from kohakuterrarium.packages.resolve import ensure_package_importable
from kohakuterrarium.packages.slots.slots import iter_package_llm_backend_entries
from kohakuterrarium.packages.walk import packages_fingerprint
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

BUILTIN_BACKEND_TYPES = frozenset({"openai", "anthropic", "codex", "grok-subscription"})
# Types bootstrap builds that are not offered for new backend records.
INTERNAL_BACKEND_TYPES = frozenset({"litellm", "fake_test", "codex-oauth", "demo"})
CREDENTIAL_MODES = ("api_key", "external", "none")
# Fields of a preset beside its context size, options and ``extra_body``.
MODEL_FIELDS = ("max_output", "temperature", "reasoning_effort", "service_tier")
_FIELDS_SENT = {
    "openai": ("max_output", "temperature", "service_tier"),
    "anthropic": ("max_output", "temperature", "service_tier"),
    "codex": ("reasoning_effort", "service_tier"),
    "grok-subscription": ("max_output", "temperature"),
}
SELECTION_FLAGS = ("exclusive_models", "locked_creature")


def model_fields(backend_type: str) -> tuple[str, ...]:
    """Which of ``MODEL_FIELDS`` a backend sends; a package's own may read them all."""
    return _FIELDS_SENT.get(backend_type, MODEL_FIELDS)


class PackageBackendError(LLMNotConfiguredError):
    """A package backend cannot be imported or does not follow the contract."""


@dataclass(frozen=True)
class PackageBackendDescriptor:
    """One ``llm_backends:`` manifest entry, validated but not imported."""

    name: str
    module: str
    class_name: str
    package: str
    display_name: str = ""
    description: str = ""
    credentials: str = "api_key"
    provider_native_tools: tuple[str, ...] = ()
    model_discovery: bool = False
    plan_windows: bool = False
    creature_class: str = ""
    exclusive_models: bool = False
    locked_creature: bool = False
    subscription: bool | None = None

    @classmethod
    def from_manifest(
        cls, package: str, entry: dict[str, Any]
    ) -> "PackageBackendDescriptor":
        """Validate a raw manifest entry; raises ``ConfigError`` naming the package."""
        name = entry.get("name")
        module = entry.get("module")
        class_name = entry.get("class") or entry.get("class_name")
        where = f"llm_backends entry {name!r} in package {package!r}"
        if not isinstance(name, str) or not name:
            raise ConfigError(f"{where} needs a 'name'")
        creature_class = _creature_class_path(entry.get("creature_class"), module)
        if entry.get("creature_class") is not None and not creature_class:
            raise ConfigError(
                f"{where} has creature_class={entry.get('creature_class')!r}; "
                "expected 'module:Class'"
            )
        has_module = isinstance(module, str) and bool(module)
        has_class = isinstance(class_name, str) and bool(class_name)
        if (has_class or not creature_class) and not has_module:
            raise ConfigError(f"{where} needs a 'module'")
        if not creature_class and not has_class:
            raise ConfigError(f"{where} needs a 'class'")
        for hook in ("model_discovery", "plan_windows"):
            if entry.get(hook) is True and not has_class:
                raise ConfigError(f"{where} needs a 'class' for {hook}")
        credentials = entry.get("credentials") or "api_key"
        if credentials not in CREDENTIAL_MODES:
            raise ConfigError(
                f"{where} has credentials={credentials!r}; "
                f"expected one of {CREDENTIAL_MODES}"
            )
        flags = _selection_flags(entry, where, creature_class)
        subscription = entry.get("subscription")
        if subscription is not None and not isinstance(subscription, bool):
            raise ConfigError(f"{where} subscription must be true or false")
        native = entry.get("provider_native_tools") or []
        if not isinstance(native, list):
            raise ConfigError(f"{where} provider_native_tools must be a list")
        return cls(
            name=name,
            module=module if isinstance(module, str) else "",
            class_name=class_name if isinstance(class_name, str) else "",
            package=package,
            display_name=str(entry.get("display_name") or ""),
            description=str(entry.get("description") or ""),
            credentials=credentials,
            model_discovery=entry.get("model_discovery") is True,
            plan_windows=entry.get("plan_windows") is True,
            provider_native_tools=tuple(str(t) for t in native if t),
            creature_class=creature_class,
            subscription=subscription,
            **flags,
        )

    @property
    def is_bound(self) -> bool:
        """True when selecting this backend builds an external creature class."""
        return bool(self.creature_class)

    @property
    def exclusive_to(self) -> str | None:
        """The creature class id that alone may select this backend's models."""
        return self.creature_class if self.exclusive_models else None

    @property
    def manages_own_credentials(self) -> bool:
        """True when KT must not ask for or require an API key."""
        return self.credentials != "api_key"

    @property
    def by_subscription(self) -> bool:
        """Whether a subscription pays: a sign-in of its own is taken for one."""
        if self.subscription is None:
            return self.credentials == "external"
        return self.subscription

    def to_backend(self) -> LLMBackend:
        """The provider record this backend contributes to ``load_backends``."""
        return LLMBackend(
            name=self.name,
            backend_type=self.name,
            provider_name=self.name,
            provider_native_tools=list(self.provider_native_tools),
        )


def _selection_flags(
    entry: dict[str, Any], where: str, creature_class: str
) -> dict[str, bool]:
    """``exclusive_models`` / ``locked_creature``; a set flag needs ``creature_class``."""
    flags: dict[str, bool] = {}
    for flag in SELECTION_FLAGS:
        value = entry.get(flag, False)
        if value is None:
            value = False
        if not isinstance(value, bool):
            raise ConfigError(f"{where} {flag} must be true or false")
        if value and not creature_class:
            raise ConfigError(f"{where} sets {flag} but has no creature_class")
        flags[flag] = value
    return flags


def _creature_class_path(raw: Any, module: Any) -> str:
    """Normalise ``creature_class`` to ``module:Class``; ``""`` when absent or malformed.

    A bare ``Class`` names a class in the entry's own ``module``.
    """
    if raw is None or not isinstance(raw, str) or not raw.strip():
        return ""
    raw = raw.strip()
    if ":" not in raw:
        return f"{module}:{raw}" if isinstance(module, str) and module else ""
    mod, _, cls_name = raw.partition(":")
    return raw if mod and cls_name and ":" not in cls_name else ""


_ScanResult = tuple[dict[str, PackageBackendDescriptor], dict[str, list[str]]]
_scan_cache: tuple[tuple, _ScanResult] | None = None


def _scan() -> _ScanResult:
    """:func:`_scan_uncached`, reused until the installed-package set changes."""
    global _scan_cache
    key = packages_fingerprint()
    if _scan_cache is None or _scan_cache[0] != key:
        _scan_cache = (key, _scan_uncached())
    valid, collisions = _scan_cache[1]
    return dict(valid), dict(collisions)


def _scan_uncached() -> _ScanResult:
    """Valid descriptors by name, plus names declared by more than one package."""
    owners: dict[str, list[str]] = {}
    valid: dict[str, PackageBackendDescriptor] = {}
    for package, entry in iter_package_llm_backend_entries():
        name = entry["name"]
        if name in BUILTIN_BACKEND_TYPES:
            logger.warning(
                "Package backend skipped (built-in type)", backend=name, package=package
            )
            continue
        owners.setdefault(name, []).append(package)
        try:
            valid[name] = PackageBackendDescriptor.from_manifest(package, entry)
        except ConfigError as exc:
            logger.warning("Package backend skipped", error=str(exc))
    collisions = {name: pkgs for name, pkgs in owners.items() if len(pkgs) > 1}
    for name in collisions:
        valid.pop(name, None)
    return valid, collisions


def _collision_error(name: str, packages: list[str]) -> ConfigError:
    return ConfigError(
        f"Collision for llm_backends name {name!r}: declared by packages "
        f"[{', '.join(packages)}]. Uninstall one or rename the entry."
    )


def package_backends() -> dict[str, PackageBackendDescriptor]:
    """Every usable package backend keyed by name.

    Built-in type names, malformed entries and names declared by more than
    one package are left out (with a log line), so one broken package does
    not disable the others.
    """
    valid, collisions = _scan()
    for name, packages in collisions.items():
        logger.error(str(_collision_error(name, packages)))
    return valid


def package_backend(name: str) -> PackageBackendDescriptor | None:
    """The descriptor for ``name``, or ``None`` when no package declares it.

    Raises:
        ConfigError: More than one package declares ``name``.
    """
    if not name or name in BUILTIN_BACKEND_TYPES:
        return None
    valid, collisions = _scan()
    if name in collisions:
        raise _collision_error(name, collisions[name])
    return valid.get(name)


# Backend type -> the package that has it on the host, for one missing here.
_packages_elsewhere: dict[str, str] = {}


def remember_package(backend_type: str, package: str) -> None:
    """Keep which package of the host provides ``backend_type``."""
    if package:
        _packages_elsewhere[backend_type] = package


def missing_backend(name: str, profile: str = "") -> PackageBackendError:
    """The error for a backend that no package here provides, with what to install."""
    who = f"Model {profile!r}" if profile else f"Provider {name!r}"
    package = _packages_elsewhere.get(name)
    if package:
        return PackageBackendError(
            f"{who} needs the package {package!r}, which is not installed on this "
            f"machine. Install it there in the Library, or with: kt install @{package}"
        )
    return PackageBackendError(
        f"{who} needs a package with the backend type {name!r}, and none that is "
        "installed on this machine has it"
    )


def load_backend_class(name: str) -> type:
    """Import the provider class for a package backend.

    Raises:
        PackageBackendError: Unknown name, import failure, missing class, or
            a class without a callable ``from_profile``.
    """
    descriptor = package_backend(name)
    if descriptor is None:
        raise missing_backend(name)
    if not descriptor.class_name:
        raise PackageBackendError(
            f"backend {name!r} (package {descriptor.package!r}) has no provider class"
        )
    where = (
        f"backend {name!r} (package {descriptor.package!r}, "
        f"{descriptor.module}.{descriptor.class_name})"
    )
    cls = _import_class(descriptor, descriptor.module, descriptor.class_name, where)
    if not descriptor.is_bound and not callable(getattr(cls, "from_profile", None)):
        raise PackageBackendError(f"{where} has no from_profile(profile) classmethod")
    return cls


def load_creature_class(name: str) -> type:
    """Import the external creature class a bound backend names.

    Only the import is checked here; the caller confirms it is an
    ``ExternalCreature`` subclass.

    Raises:
        PackageBackendError: Unknown or unbound name, import failure, missing class.
    """
    descriptor = package_backend(name)
    if descriptor is None:
        raise missing_backend(name)
    if not descriptor.is_bound:
        raise PackageBackendError(
            f"No installed package binds backend {name!r} to a creature class"
        )
    module_name, _, class_name = descriptor.creature_class.partition(":")
    where = (
        f"creature class of backend {name!r} (package {descriptor.package!r}, "
        f"{descriptor.creature_class})"
    )
    return _import_class(descriptor, module_name, class_name, where)


def _import_class(
    descriptor: PackageBackendDescriptor, module_name: str, class_name: str, where: str
) -> type:
    ensure_package_importable(descriptor.package)
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        raise PackageBackendError(f"Cannot import {where}: {exc}") from exc
    cls = getattr(module, class_name, None)
    if not isinstance(cls, type):
        raise PackageBackendError(f"Class not found for {where}")
    return cls


def bound_backend(backend_type: str) -> PackageBackendDescriptor | None:
    """The descriptor when ``backend_type`` is bound to a creature class, else ``None``.

    While scripted models are required no backend is bound, so no external
    agent starts.
    """
    if scripted_models():
        return None
    try:
        descriptor = package_backend(backend_type)
    except ConfigError:
        return None
    return descriptor if descriptor is not None and descriptor.is_bound else None


def exclusive_to(backend_type: str) -> str | None:
    """The creature class id ``backend_type``'s models are exclusive to, else ``None``."""
    descriptor = bound_backend(backend_type)
    return descriptor.exclusive_to if descriptor is not None else None


def provider_title(provider: str) -> str:
    """What the package that brings ``provider`` calls it on a screen, else ``""``."""
    descriptor = _scan()[0].get(provider)
    return descriptor.display_name if descriptor is not None else ""


def locked_backends() -> dict[str, PackageBackendDescriptor]:
    """Bound backends whose creature class may select only their models."""
    return {name: d for name, d in sorted(_scan()[0].items()) if d.locked_creature}


def any_bound_backend() -> bool:
    """Whether any installed package binds a backend to a creature class."""
    return not scripted_models() and any(d.is_bound for d in _scan()[0].values())


def ensure_unbound(backend_type: str, purpose: str = "a model") -> None:
    """Refuse to use a bound backend as a model.

    Raises:
        ExternalBackendBindingError: ``backend_type`` is bound to a creature class.
    """
    descriptor = bound_backend(backend_type)
    if descriptor is None:
        return
    raise ExternalBackendBindingError(
        f"Backend {backend_type!r} (package {descriptor.package!r}) runs its own "
        f"creature ({descriptor.creature_class}) and cannot be used as {purpose}. "
        "Create a creature with one of its models instead."
    )


def backend_doctor(name: str) -> str | None:
    """Run the provider class's optional ``doctor()`` status check.

    A bound backend without a provider class runs its creature class's check.
    Returns its status line, or ``None`` when the class defines no check.
    Exceptions from the check propagate as the failure detail.
    """
    descriptor = package_backend(name)
    if descriptor is not None and not descriptor.class_name:
        owner = load_creature_class(name)
    else:
        owner = load_backend_class(name)
    check = getattr(owner, "doctor", None)
    if not callable(check):
        return None
    result = check()
    return str(result) if result is not None else None
