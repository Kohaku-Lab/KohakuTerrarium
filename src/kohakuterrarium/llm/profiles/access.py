"""Which models a creature may select, read only from backend flags.

A bound ``llm_backends:`` entry may set ``exclusive_models`` (only creatures
of its ``creature_class`` may select its models) and ``locked_creature``
(creatures of its ``creature_class`` may select only its models). With both
unset this module restricts nothing. Every model switch calls
:func:`check_model_selection`; status payloads report
:func:`selection_status` so UIs can apply the same rule.
"""

from typing import Any

from kohakuterrarium.errors import ModelSelectionRestrictedError
from kohakuterrarium.llm.profiles.backend_registry import (
    bound_backend,
    load_creature_class,
    locked_backends,
    package_backends,
)
from kohakuterrarium.llm.profiles.resolve import LLMProfile, profile_to_identifier
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _is_external(agent: Any) -> bool:
    return bool(getattr(type(agent), "is_external_creature", False))


def _of_bound_class(agent: Any, backend_type: str) -> bool:
    """Whether ``agent`` is a creature of the class ``backend_type`` is bound to."""
    if not _is_external(agent) or bound_backend(backend_type) is None:
        return False
    try:
        return isinstance(agent, load_creature_class(backend_type))
    except Exception as exc:
        logger.debug(
            "Bound creature class unavailable", backend=backend_type, error=str(exc)
        )
        return False


def _locks_of(agent: Any) -> list[str]:
    """Names of the ``locked_creature`` backends bound to ``agent``'s class."""
    if not _is_external(agent):
        return []
    return [name for name in locked_backends() if _of_bound_class(agent, name)]


def _agent_name(agent: Any) -> str:
    config = getattr(agent, "config", None)
    return str(getattr(config, "name", "") or type(agent).__name__)


def _allowed(agent: Any, backend_type: str, locks: list[str]) -> bool:
    descriptor = bound_backend(backend_type)
    if descriptor is not None and descriptor.exclusive_models:
        if not _of_bound_class(agent, backend_type):
            return False
    return not locks or backend_type in locks


def model_selectable(agent: Any, backend_type: str) -> bool:
    """Whether ``agent`` may select a model of ``backend_type``."""
    return _allowed(agent, backend_type, _locks_of(agent))


def selectable_entries(agent: Any, entries: list[dict]) -> list[dict]:
    """The model-listing rows (keyed by ``backend_type``) ``agent`` may select.

    ``agent=None`` keeps every row.
    """
    if agent is None:
        return list(entries)
    locks = _locks_of(agent)
    verdicts: dict[str, bool] = {}
    kept = []
    for entry in entries:
        backend = str(entry.get("backend_type") or "")
        if backend not in verdicts:
            verdicts[backend] = _allowed(agent, backend, locks)
        if verdicts[backend]:
            kept.append(entry)
    return kept


def row_selectable(row: dict[str, Any], status: dict[str, Any]) -> bool:
    """Whether the creature of ``status`` (:func:`selection_status`) may select ``row``.

    The rule for a client that has only payloads: ``row`` carries ``exclusive_to`` and
    ``backend_type``, as preset and backend listings do.
    """
    owner = row.get("exclusive_to")
    if owner and owner != status.get("creature_class"):
        return False
    locked = status.get("locked_backend")
    return not locked or row.get("backend_type") == locked


def check_model_selection(agent: Any, profile: LLMProfile) -> None:
    """Refuse ``profile`` when a backend flag forbids it for ``agent``.

    Raises:
        ModelSelectionRestrictedError: ``exclusive_models`` of the profile's
            backend excludes ``agent``'s class, or ``locked_creature`` of a
            backend bound to ``agent``'s class excludes the profile's backend.
    """
    backend = getattr(profile, "backend_type", "") or ""
    name = _agent_name(agent)
    descriptor = bound_backend(backend)
    if descriptor is not None and descriptor.exclusive_models:
        if not _of_bound_class(agent, backend):
            raise ModelSelectionRestrictedError(
                f"Models of backend {backend!r} can only be used by "
                f"{descriptor.creature_class} creatures; {name!r} is not one"
            )
    locks = _locks_of(agent)
    if locks and backend not in locks:
        allowed = " or ".join(repr(lock) for lock in locks)
        raise ModelSelectionRestrictedError(
            f"This creature ({name!r}) can only use models of backend {allowed}; "
            f"{profile_to_identifier(profile)!r} is a model of backend {backend!r}"
        )


def creature_class_id(agent: Any) -> str | None:
    """The ``creature_class`` id of a backend bound to ``agent``'s class, else ``None``.

    The backend of the current model is preferred when several bind the class.
    """
    if not _is_external(agent):
        return None
    current = getattr(getattr(agent, "llm", None), "backend_type", "") or ""
    names = sorted(n for n, d in package_backends().items() if d.is_bound)
    if current in names:
        names.remove(current)
        names.insert(0, current)
    for name in names:
        if _of_bound_class(agent, name):
            return bound_backend(name).creature_class
    return None


def supports_history_edit(agent: Any) -> bool:
    """Whether ``agent`` can edit its conversation history (regenerate / edit / rewind).

    Normal agents own KT-side history and always can; an external creature can
    only when it declares the ``history_edit`` interface.
    """
    if not _is_external(agent):
        return True
    supports = getattr(agent, "supports", None)
    if not callable(supports):
        return False
    return bool(supports("history_edit"))


def supports_becoming_two(agent: Any) -> bool:
    """Whether a second creature can go on with the past of ``agent``: KT has the
    conversation, and no other program keeps it."""
    return not _is_external(agent)


def creature_capabilities(agent: Any) -> dict[str, bool]:
    """The capability flags a creature listing advertises for its agent."""
    return {
        "history_edit": supports_history_edit(agent),
        "become_two": supports_becoming_two(agent),
    }


def normalize_capabilities(raw: Any) -> dict[str, bool]:
    """A fresh capabilities dict, fully capable when ``raw`` is unusable.

    Unknown shapes normalize to every capability (the safe default: UIs keep the
    affordances visible); known keys are coerced to ``bool``. An older machine does not
    tell ``become_two``; who cannot edit its history there is run by another program.
    """
    told = raw if isinstance(raw, dict) else {}
    told = {str(key): bool(value) for key, value in told.items()}
    edits = told.setdefault("history_edit", True)
    return {**told, "become_two": told.get("become_two", edits)}


def selection_status(agent: Any) -> dict[str, str | None]:
    """``creature_class`` and ``locked_backend`` of ``agent`` for status payloads."""
    locks = _locks_of(agent)
    return {
        "creature_class": creature_class_id(agent),
        "locked_backend": locks[0] if locks else None,
    }
