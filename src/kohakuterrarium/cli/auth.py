"""Choose a provider's sign-in method for the terminal."""

from kohakuterrarium.cli.identity.codex import login_cli as _codex_login
from kohakuterrarium.cli.identity.keys import login_with_api_key
from kohakuterrarium.cli.words import say
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.studio.identity.llm.backends import get_backend
from kohakuterrarium.studio.setup.known_programs import PROGRAMS


def login_cli(provider: str, device_auth: bool = False) -> int:
    """Authenticate with a built-in or custom provider profile.

    ``device_auth`` signs in to Codex with a code instead of this computer's browser.
    """
    known = ", ".join(sorted(load_backends()))
    if not provider:
        print(say("Name a provider: {names}", names=known))
        return 2
    backend = get_backend(provider)
    if backend is None:
        unknown = "There is no provider '{name}'. There are: {names}"
        print(say(unknown, name=provider, names=known))
        return 1
    # Codex uses OAuth only for the default endpoint; a custom base URL selects
    # API-key authentication consistently across bootstrap and UI availability.
    if backend.backend_type == "codex" and not backend.base_url:
        return _codex_login("code" if device_auth else "")
    if backend.backend_type == "grok-subscription":
        way = (
            "Sign in with `grok login`. Check that `grok models` shows grok.com "
            "and run `kt setup --source grok-cli`. For an xAI login in OpenCode, "
            "run `kt setup --source opencode`."
        )
        print(say(way))
        return 1
    if program := PROGRAMS.get(provider):
        way = "{name} has a sign-in of its own. Run: {command}"
        print(say(way, name=program.name, command=program.sign_in))
        return 1
    descriptor = package_backend(backend.backend_type)
    if descriptor is not None and descriptor.manages_own_credentials:
        print(
            say(
                "You sign in to {name} through its package {package}; KT keeps no key for it.",
                name=provider,
                package=descriptor.package,
            )
        )
        return 1
    return login_with_api_key(provider, backend.api_key_env)
