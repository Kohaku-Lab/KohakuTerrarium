"""Delete a provider, with its presets or without them.

Presets that stay are listed as before and work again once a provider of that
name is added. A setting that names a deleted preset is taken out with it.
"""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

from kohakuterrarium.llm.presets.store import (
    load_presets,
    model_settings,
    serialize_user_data,
)
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import (
    is_builtin_backend,
    load_backends,
    profile_trial,
    profile_update,
    write_yaml_locked,
)
from kohakuterrarium.llm.profiles.outage import without_outage
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    get_profile,
    preset_provider,
)

DEFAULT = "default"
SUBAGENT = "subagent"
CHILD = "child"
COMPACT = "compact"
PICTURES = "pictures"
VOICE = "voice"


@dataclass(frozen=True)
class ModelUse:
    """A setting that names a model; ``name`` says which one of its ``kind``."""

    kind: str
    name: str
    model: str


@dataclass(frozen=True)
class DeletedProvider:
    """What went with a provider, and which settings are without a model now."""

    name: str
    # Selectors of its presets: those deleted, and those left without a provider.
    presets: tuple[str, ...] = ()
    kept_presets: tuple[str, ...] = ()
    without_model: tuple[ModelUse, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "presets": list(self.presets),
            "kept_presets": list(self.kept_presets),
            "without_model": [asdict(use) for use in self.without_model],
        }


def presets_of(provider: str) -> list[str]:
    """The names of the user's presets of ``provider``."""
    return sorted(
        name for owner, name in load_presets(include_remote=False) if owner == provider
    )


@profile_update()
def delete_backend(
    name: str, *, presets: bool = False, uses: Iterable[ModelUse] = ()
) -> DeletedProvider | None:
    """Delete the user's provider ``name`` and its key; ``None`` when there is none.

    With ``presets`` its presets go in the same write, and so does every model
    setting of this file that named one of them. ``uses`` are settings kept
    elsewhere: they are only looked at for the answer.

    Raises:
        ValueError: ``name`` is a built-in provider.
    """
    backends = load_backends(include_remote=False)
    backend = backends.pop(name, None)
    if backend is not None and is_builtin_backend(backend):
        raise ValueError(f"Cannot delete built-in provider: {name}")
    if backend is None or "backends" not in serialize_user_data({}, {name: backend}):
        return None

    saved = load_presets(include_remote=False)
    own = tuple(f"{name}/{preset}" for owner, preset in saved if owner == name)
    if presets:
        saved = {key: preset for key, preset in saved.items() if key[0] != name}
    settings = model_settings()
    tables = {SUBAGENT: settings["subagent_models"], CHILD: settings["child_models"]}
    single = {DEFAULT: "default_model", COMPACT: "compact_model"}
    named = []
    if settings["default_model"]:
        named.append(ModelUse(DEFAULT, "", get_default_model()))
    if settings["compact_model"]:
        named.append(ModelUse(COMPACT, "", settings["compact_model"]))
    for kind, table in tables.items():
        named += [ModelUse(kind, entry, model) for entry, model in table.items()]
    named = [use for use in (*named, *uses) if preset_provider(use.model) == name]

    store = serialize_user_data(saved, backends, **settings)
    with profile_trial(store):
        lost = tuple(use for use in named if not _resolves(use.model))
        replaced = name in load_backends(include_remote=False)
    if presets:
        for use in lost:
            if use.kind in single:
                settings[single[use.kind]] = ""
            elif use.kind in tables:
                del tables[use.kind][use.name]
    if not replaced:
        pictures = settings["pictures"] = {**settings["pictures"]}
        pictures["picture_models"].pop(name, None)
        if pictures["picture_model"].startswith(f"{name}/"):
            lost += (ModelUse(PICTURES, "", pictures["picture_model"]),)
            pictures["picture_model"] = ""
        voice = settings["voice"] = {**settings["voice"]}
        voice["voice_models"].pop(name, None)
        if voice["voice_model"].startswith(f"{name}/"):
            lost += (ModelUse(VOICE, "", voice["voice_model"]),)
            voice["voice_model"] = ""
    store = serialize_user_data(saved, backends, **settings)
    write_yaml_locked(without_outage(store, name))
    save_api_key(name, "")
    return DeletedProvider(
        name,
        presets=own if presets else (),
        kept_presets=() if presets or replaced else own,
        without_model=lost,
    )


def _resolves(selector: str) -> bool:
    try:
        return get_profile(selector) is not None
    except ValueError:
        return False


__all__ = [
    "CHILD",
    "COMPACT",
    "DEFAULT",
    "DeletedProvider",
    "ModelUse",
    "PICTURES",
    "SUBAGENT",
    "delete_backend",
    "presets_of",
]
