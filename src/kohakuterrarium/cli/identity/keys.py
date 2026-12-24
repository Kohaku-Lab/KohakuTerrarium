"""CLI API key management — list/set/delete + login passthrough."""

import getpass

from kohakuterrarium.cli.config.prompts import confirm as _confirm
from kohakuterrarium.cli.words import say
from kohakuterrarium.studio.identity.api_keys import (
    get_existing_key,
    key_provider_names,
    list_keys_for_cli,
    remove_key,
    set_key,
)
from kohakuterrarium.studio.identity.settings import config_paths


def _prompt_for_key(prompt: str) -> str | None:
    """Read a secret without echoing it, returning ``None`` when cancelled."""
    try:
        return getpass.getpass(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print(say("\nCancelled"))
        return None


def _say_saved(provider: str) -> None:
    print(say("The key for {name} is saved.", name=provider))
    print(say("A KT that runs on this computer takes it at its next turn."))


def _unknown_provider(provider: str) -> int:
    unknown = "There is no provider '{name}'. There are: {names}"
    print(say(unknown, name=provider, names=", ".join(key_provider_names())))
    return 1


def list_cli() -> int:
    """List provider key sources with masked values."""
    print(say("API keys file: {path}", path=config_paths()["api_keys"]))
    print()
    rows = list_keys_for_cli()
    for row in rows:
        print(
            f"{row['provider']:<20} {row['env_var']:<24} "
            f"{row['source']:<8} {row['shown']}"
        )
    return 0


def set_cli(provider: str, value: str | None) -> int:
    """Store an API key for a configured provider."""
    key = value or _prompt_for_key(
        say("Key for {name} (it is not shown): ", name=provider)
    )
    if key is None:
        return 0
    if not key:
        print(say("No key was given."))
        return 1
    try:
        set_key(provider, key)
    except LookupError:
        return _unknown_provider(provider)
    except ValueError as e:
        print(str(e))
        return 1
    _say_saved(provider)
    return 0


def delete_cli(provider: str) -> int:
    """Delete a stored provider key after confirmation."""
    if not _confirm(
        say("Delete the stored key for {name}?", name=provider), default=False
    ):
        print(say("Cancelled."))
        return 0
    try:
        remove_key(provider)
    except ValueError as exc:
        print(str(exc))
        return 1
    except LookupError:
        return _unknown_provider(provider)
    print(say("The key for {name} is deleted.", name=provider))
    return 0


def login_with_api_key(provider: str, env_var: str) -> int:
    """Interactive ``kt login <provider>`` for API-key providers."""
    existing = get_existing_key(provider)
    if existing:
        masked = f"{existing[:4]}...{existing[-4:]}" if len(existing) > 8 else "****"
        print(say("{name} has a key already: {key}", name=provider, key=masked))
        answer = input(say("Replace it? [y/N]: ")).strip().lower()
        if answer != "y":
            return 0

    if env_var:
        without = "Without a stored key, KT reads the variable {name}."
        print(say(without, name=env_var))
    key = _prompt_for_key(say("Key for {name} (it is not shown): ", name=provider))
    if key is None:
        return 0

    if not key:
        print(say("No key was given."))
        return 1

    try:
        set_key(provider, key)
    except LookupError as e:
        print(str(e))
        return 1
    except ValueError as e:
        print(str(e))
        return 1
    _say_saved(provider)
    print(say("Its models: {command}", command="kt model list"))
    default = f"kt model default {provider}/<model>"
    print(say("Make one the default: {command}", command=default))
    return 0
