"""Default-model selection — read/write the canonical default identifier."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.llm.profiles.backends import check_profiles_readable
from kohakuterrarium.llm.profiles.compaction.model import set_compact_model
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    list_all,
    missing_provider,
    near_models,
    profile_to_identifier,
    set_default_model,
    unresolved_model,
)
from kohakuterrarium.studio.identity.llm.profiles import (
    get_profile_for_identifier,
    split_identifier,
)


def get_default() -> str:
    """Return the configured default model as ``provider/name``."""
    return get_default_model()


def read_default() -> tuple[str, bool]:
    """The default model as pages show it, and whether it names an unknown option.

    A selector written by hand (``name@high``) is answered in the full form.
    """
    chosen = get_default_model()
    try:
        profile = get_profile_for_identifier(chosen) if chosen else None
    except ValueError:
        return chosen, True
    return (profile_to_identifier(profile) if profile else chosen), False


def set_default(identifier: str) -> str:
    """Set the default model identifier, or clear it with an empty string."""
    set_default_model(identifier)
    return identifier


def resolve_and_set_default(name: str) -> tuple[str, str | None]:
    """Resolve a bare or qualified model name and make it the default.

    Success returns the canonical identifier with no error. Failure returns an
    empty identifier and a caller-facing message.
    """
    identifier, error = _resolved(name)
    return _chosen(set_default_model, identifier) if not error else (identifier, error)


def choose_compact_model(name: str) -> tuple[str, str | None]:
    """Make ``name`` the model for compactions, an empty one the creature's own.

    Answers as :func:`resolve_and_set_default` does.
    """
    identifier, error = _resolved(name) if name else ("", None)
    return _chosen(set_compact_model, identifier) if not error else (identifier, error)


def _chosen(save: Callable[[str], None], identifier: str) -> tuple[str, str | None]:
    """Save the choice; what no setting may name is answered in words."""
    try:
        save(identifier)
    except ValueError as e:
        return "", str(e)
    return identifier, None


def _resolved(name: str) -> tuple[str, str | None]:
    _ = split_identifier(name)
    check_profiles_readable()
    try:
        profile = get_profile_for_identifier(name)
    except ValueError as e:
        return "", str(e)
    if not profile and missing_provider(name):
        return "", str(unresolved_model(name))
    if not profile:
        near = ", ".join(near_models(name))
        hint = f". Did you mean {near}?" if near else ""
        return "", f"Preset not found: {name}{hint}"
    # Round-trip the variation selections too; rebuilding "provider/name" by
    # hand dropped them, so `kt model default x@reasoning=ultra` silently
    # stored plain x.
    return profile_to_identifier(profile), None


def list_all_models_combined() -> list[dict[str, Any]]:
    """Return the HTTP-facing combined view of user and built-in models."""
    return list_all()
