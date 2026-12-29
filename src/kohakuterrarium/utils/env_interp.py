"""Environment-variable interpolation for configuration values.

Expands ``${VAR}`` and ``${VAR:default}`` markers inside strings (and,
recursively, inside dict/list structures) against ``os.environ``. The
lookup happens at call time, so re-running the loader after the process
mutates its own environment picks up the new values — there is no
import-time snapshot to go stale.

This lives in :mod:`utils` (the shared bottom layer) so both the agent
config loader (:mod:`core.config`) and the LLM provider/profile loader
(:mod:`llm.backends`) can apply the exact same semantics without an
``llm -> core`` dependency.
"""

import os
import re
from collections.abc import Callable
from typing import Any

# ``${VAR}`` or ``${VAR:default}``. The var name excludes ``}`` and ``:``;
# the optional default (after ``:``) excludes ``}``.
ENV_VAR_PATTERN = re.compile(r"\$\{([^}:]+)(?::([^}]*))?\}")


# Settings that name a variable holding a key, and the address the key is sent to.
KEY_SETTINGS = frozenset({"api_key_env", "base_url"})


def without_env_vars(value: Any) -> Any:
    """:func:`interpolate_env_vars` for a config that may not read the environment.

    Every variable counts as undefined, and no marker is left for a later expansion.
    Settings that say which key goes to which address are left out.
    """
    if isinstance(value, str):
        while ENV_VAR_PATTERN.search(value):
            value = ENV_VAR_PATTERN.sub(lambda match: match.group(2) or "", value)
        return value
    if isinstance(value, dict):
        return {
            k: without_env_vars(v) for k, v in value.items() if k not in KEY_SETTINGS
        }
    if isinstance(value, list):
        return [without_env_vars(v) for v in value]
    return value


def literally(value: Any) -> Any:
    """``value`` written so that :func:`interpolate_env_vars` gives it back unchanged."""
    if isinstance(value, str) and ENV_VAR_PATTERN.search(value):
        return value.replace("${", "${KT_NO_VARIABLE:$}{")
    if isinstance(value, dict):
        return {k: literally(v) for k, v in value.items()}
    if isinstance(value, list):
        return [literally(v) for v in value]
    return value


def interpolate_env_vars(
    value: Any, find: Callable[[str], str | None] | None = None
) -> Any:
    """Recursively interpolate ``${VAR}`` / ``${VAR:default}`` in ``value``.

    ``find`` gives the value of a name, None without one; the default is the environment.

    Strings are expanded; dicts and lists are walked and rebuilt; every
    other type is returned unchanged. An undefined variable with no
    default collapses to the empty string (matching the historical
    agent-config behaviour).
    """
    look_up = find or os.environ.get
    if isinstance(value, str):

        def replace_env(match: re.Match) -> str:
            found = look_up(match.group(1))
            return found if found is not None else match.group(2) or ""

        return ENV_VAR_PATTERN.sub(replace_env, value)
    if isinstance(value, dict):
        return {k: interpolate_env_vars(v, look_up) for k, v in value.items()}
    if isinstance(value, list):
        return [interpolate_env_vars(v, look_up) for v in value]
    return value


def is_only_default(value: Any, find: Callable[[str], str | None]) -> bool:
    """Whether ``value`` is a text whose variables nobody set, so that only the
    defaults written with them speak. ``find`` gives the value of a name."""
    if not isinstance(value, str):
        return False
    names = [match.group(1) for match in ENV_VAR_PATTERN.finditer(value)]
    return bool(names) and all(find(name) is None for name in names)


def unset_env_vars(value: Any) -> list[str]:
    """Return the names ``value`` references as ``${VAR}`` that are not set."""
    return [name for name in named_env_vars(value) if name not in os.environ]


def named_env_vars(value: Any) -> list[str]:
    """Return the names ``value`` references as ``${VAR}``.

    Only markers without a default count; names are listed once, in order
    of first use. Walks dicts and lists like :func:`interpolate_env_vars`.
    """
    found: list[str] = []
    stack = [value]
    while stack:
        current = stack.pop(0)
        if isinstance(current, str):
            for match in ENV_VAR_PATTERN.finditer(current):
                name = match.group(1)
                if match.group(2) is None and name not in found:
                    found.append(name)
        elif isinstance(current, dict):
            stack[:0] = list(current.values())
        elif isinstance(current, list):
            stack[:0] = list(current)
    return found
