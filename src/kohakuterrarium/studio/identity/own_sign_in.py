"""Providers that take no API key: the way to sign in to each."""

from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.setup.known_programs import PROGRAMS

_COMMAND = "{name} has a sign-in of its own. Run: {command}"
_GROK = (
    "Sign in with `grok login`. Check that `grok models` shows grok.com "
    "and run `kt setup --source grok-cli`. For an xAI login in OpenCode, "
    "run `kt setup --source opencode`."
)
_PACKAGE = (
    "You sign in to {name} through its package {package}; KT keeps no key for it."
)


class NoKeyTakenError(KTError, ValueError):
    """A key was given for a provider that uses none; the text is the way to sign in."""


def own_sign_in(backend: LLMBackend | None) -> str:
    """How to sign in to a provider that uses no API key; "" for one that takes a key."""
    if backend is None:
        return ""
    if backend.backend_type == "codex" and not backend.base_url:
        command = f"kt login {backend.name}"
        return _COMMAND.format(name=backend.name, command=command)
    if backend.backend_type == "grok-subscription":
        return _GROK
    package = package_backend(backend.backend_type)
    if package is None or not package.manages_own_credentials:
        return ""
    if program := PROGRAMS.get(backend.name):
        return _COMMAND.format(name=program.name, command=program.sign_in)
    return _PACKAGE.format(name=backend.name, package=package.package)


__all__ = ["NoKeyTakenError", "own_sign_in"]
