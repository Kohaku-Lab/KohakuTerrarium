"""The models that can be used now, written as every ``llm`` argument takes them, and what
is wrong with another name."""

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from kohakuterrarium.llm.demo.profile import is_demo
from kohakuterrarium.llm.presets.store import load_presets
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.backend_registry import bound_backend, package_backend
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import (
    get_profile,
    likeness,
    list_all,
    provider_available,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile
from kohakuterrarium.llm.profiles.variations import (
    normalize_variation_selections,
    parse_variation_selector,
)


@dataclass(frozen=True)
class UsableModel:
    """A model whose provider has its key or sign-in."""

    # ``provider/name``; ``@group=option`` may follow.
    selector: str
    options: dict[str, list[str]] = field(default_factory=dict)
    # Names of context sizes that ``@context=`` takes beside numbers.
    sizes: dict[str, int] = field(default_factory=dict)
    # Whether a list shows it at once, and not only when somebody looks for more.
    front: bool = True
    # Whether another program runs the creature that uses it.
    outside: bool = False

    @property
    def provider(self) -> str:
        return self.selector.partition("/")[0]

    @property
    def written(self) -> str:
        """The selector with all that may follow it, in brackets."""
        return with_options(self.selector, self.options)

    def fits_like(self, other: "UsableModel") -> bool:
        """Whether both are written alike, in whatever order their options stand."""
        mine, theirs = (
            {group: set(names) for group, names in one.options.items()}
            for one in (self, other)
        )
        return self.selector == other.selector and mine == theirs

    def to_dict(self) -> dict[str, Any]:
        """Plain data; the options as pairs, since a link does not keep the order of keys."""
        return {**asdict(self), "options": [*map(list, self.options.items())]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "UsableModel":
        """The model that a machine told, whose KT may know more or less of one."""
        known = {one.name for one in fields(cls)}
        told = {key: value for key, value in data.items() if key in known}
        return cls(**{**told, "options": dict(told.get("options") or ())})


def with_options(name: str, options: Mapping[str, Iterable[str]]) -> str:
    """The ``name`` of a model with all that may follow it, in brackets."""
    return f"{name} [@{_all(options)}]" if options else name


def _all(options: Mapping[str, Iterable[str]]) -> str:
    return ",".join(f"{group}={'|'.join(names)}" for group, names in options.items())


def usable_models(*, to_lend: bool = False) -> list[UsableModel]:
    """Every model whose provider can be used here, by provider (requires blocking).

    ``to_lend`` leaves out those whose sign-in stays on this computer.
    """
    rows = [row for row in list_all() if row["available"]]
    backends, saved = load_backends(), load_presets()
    ready = {
        provider: provider_available(provider)
        and not (to_lend and _stays_here(backends.get(provider)))
        for provider in dict.fromkeys(row["provider"] for row in rows)
    }
    order = list(ready)
    rows = [row for row in rows if ready[row["provider"]]]
    rows.sort(key=lambda row: (order.index(row["provider"]), not row["front"]))
    return [
        UsableModel(
            selector=f"{row['provider']}/{row['name']}",
            options={g: list(o) for g, o in row["variation_groups"].items() if o},
            sizes=dict(own.context_aliases) if own else {},
            front=row["front"],
            outside=bound_backend(row["backend_type"]) is not None,
        )
        for row in rows
        for own in (saved.get((row["provider"], row["name"])),)
    ]


def _stays_here(backend: LLMBackend | None) -> bool:
    """Whether the sign-in of a provider is never lent to another machine."""
    if backend is None or backend.backend_type == "grok-subscription":
        return True
    package = package_backend(backend.backend_type)
    return package is not None and package.manages_own_credentials


def model_refusal(
    selector: str, usable: Iterable[UsableModel], *, machine: str = ""
) -> str:
    """Why no creature can start with ``selector``, and what comes closest to it.

    Empty when one can. ``usable`` are the models of ``machine``, or of this one.
    """
    known = {one.selector: one for one in usable}
    base = selector.partition("@")[0].strip()
    row = known.get(base)
    if row is None and (profile := _profile(selector) or _profile(base)) is not None:
        if is_demo(base):
            return ""
        full = f"{profile.provider}/{profile.name}"
        row = known.get(full)
        if row is None:
            return _not_signed_in(full, profile.provider, known.values(), machine)
        if _profile(selector) is not None:
            return ""
    if row is not None:
        return _wrong_options(selector, row)
    where = f"on {machine}" if machine else "here"
    near = near_usable(base, known.values())
    closest = f" Closest: {', '.join(near)}." if near else ""
    return f"No model that can be used {where} is called {base!r}.{closest}"


def _profile(selector: str) -> LLMProfile | None:
    """The model a name stands for, whether or not it can be used."""
    try:
        return get_profile(selector) if selector else None
    except ValueError:
        return None


def _wrong_options(selector: str, row: UsableModel) -> str:
    provider, _, name = row.selector.partition("/")
    groups = {group: {one: {} for one in names} for group, names in row.options.items()}
    preset = LLMPreset(
        name=name,
        model=name,
        provider=provider,
        variation_groups=groups,
        context_aliases=dict(row.sizes),
    )
    try:
        normalize_variation_selections(parse_variation_selector(selector)[1], preset)
    except ValueError as exc:
        takes = _all(row.options) or "no options"
        return f"{str(exc).rstrip('.')}. {row.selector} takes {takes}."
    return ""


def _not_signed_in(
    full: str, provider: str, usable: Iterable[UsableModel], machine: str
) -> str:
    where = f"on {machine}" if machine else "here"
    said = f"{full} cannot be used {where}: {provider} has no key or sign-in, "
    said += "which only the user can add, under Settings > Models."
    if not machine and login_consent.waiting(provider):
        said += " There is a login that the user has not let KT use yet."
    name = full.partition("/")[2]
    same = [one.selector for one in usable if one.selector.partition("/")[2] == name]
    if same:
        said += f" The same model: {', '.join(same)}."
    return said


def near_usable(name: str, usable: Iterable[UsableModel], limit: int = 3) -> list[str]:
    """The selectors that ``name`` was probably meant to be, the closest first.

    When models have this very name, those are all.
    """
    owner, _, bare = name.lower().rpartition("/")
    exact, found = [], []
    for one in usable:
        provider, _, own = one.selector.lower().partition("/")
        if bare and own == bare:
            exact.append(one.selector)
        elif close := likeness(name, provider, own):
            elsewhere = bool(owner) and provider != owner
            found.append((elsewhere, not one.front, -close, one.selector))
    return exact or [found_one[-1] for found_one in sorted(found)[:limit]]


__all__ = [
    "UsableModel",
    "model_refusal",
    "near_usable",
    "usable_models",
    "with_options",
]
