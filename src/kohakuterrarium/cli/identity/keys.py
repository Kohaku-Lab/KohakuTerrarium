"""CLI API key management — list/set/delete + login passthrough."""

import getpass
from typing import Any

from kohakuterrarium.cli.config.prompts import confirm as _confirm
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import table
from kohakuterrarium.studio.identity.api_keys import (
    add_key,
    change_keys,
    check_takes_key,
    get_existing_key,
    key_provider_names,
    list_keys_for_cli,
    remove_key,
    set_key,
)
from kohakuterrarium.studio.identity.own_sign_in import NoKeyTakenError
from kohakuterrarium.studio.identity.settings import config_paths

# By the kind of ``llm.keys.states.KeyState``.
_STATES = {
    "limited": "rests for a moment",
    "spent": "nothing left",
    "wrong": "not accepted",
}
_FROM = {"stored": "saved", "env": "from the variable", "missing": "none yet"}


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
    head = ("provider", "variable", "key", "", "")
    lines = []
    for row in list_keys_for_cli():
        keys = row["keys"]["keys"]
        if len(keys) < 2:
            shown = row["shown"] if row["source"] == "stored" else ""
            state = _state_of(keys[0]) if keys else ""
            source = say(_FROM[row["source"]])
            lines.append((row["provider"], row["env_var"], source, shown, state))
            continue
        for at, key in enumerate(keys):
            first = (row["provider"], row["env_var"]) if at == 0 else ("", "")
            shown = "" if key["source"] == "env" else key["masked"]
            lines.append((*first, _name_of(key), shown, _state_of(key)))
        if not row["keys"]["rotate"]:
            lines.append(("", "", say("only the first one is used"), "", ""))
    print("\n".join(table((say(name) if name else "" for name in head), lines)))
    return 0


def _name_of(key: dict[str, Any]) -> str:
    return key["name"] or say("Key 1")


def _state_of(key: dict[str, Any]) -> str:
    return say(_STATES[key["state"]["kind"]]) if key["state"] else ""


def _keys_of(provider: str) -> list[dict[str, Any]]:
    """The keys of a provider. Raises ``LookupError`` without such a provider."""
    for row in list_keys_for_cli():
        if row["provider"] == provider:
            return row["keys"]["keys"]
    raise LookupError(provider)


def _called(keys: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    named = (key for key in keys if _name_of(key).lower() == name.lower())
    return next(named, None)


def _no_such_key(provider: str, keys: list[dict[str, Any]]) -> int:
    names = ", ".join(map(_name_of, keys)) or "-"
    print(say("Say which key of {name}: {keys}", name=provider, keys=names))
    return 1


def set_cli(provider: str, value: str | None, name: str | None = None) -> int:
    """Store an API key for a configured provider: the first one, or that of ``name``."""
    try:
        check_takes_key(provider)
    except NoKeyTakenError as e:
        print(reason(e))
        return 1
    key = value or _prompt_for_key(
        say("Key for {name} (it is not shown): ", name=provider)
    )
    if key is None:
        return 0
    if not key:
        print(say("No key was given."))
        return 1
    try:
        there = _called(_keys_of(provider), name) if name else None
        if there is not None:
            change_keys(provider, key_id=there["id"], key=key)
        elif name:
            add_key(provider, key, name)
        else:
            set_key(provider, key)
    except LookupError:
        return _unknown_provider(provider)
    except ValueError as e:
        print(reason(e))
        return 1
    _say_saved(provider)
    return 0


def delete_cli(provider: str, name: str | None = None) -> int:
    """Delete a stored provider key after confirmation."""
    try:
        keys = _keys_of(provider)
    except LookupError:
        return _unknown_provider(provider)
    there = _called(keys, name) if name else None
    if there is None and (name or len(keys) > 1):
        return _no_such_key(provider, keys)
    asked = say("Delete the stored key for {name}?", name=provider)
    if there is not None:
        asked = f"{asked} ({_name_of(there)})"
    if not _confirm(asked, default=False):
        print(say("Cancelled."))
        return 0
    try:
        remove_key(provider, there["id"] if there is not None else "")
    except ValueError as exc:
        print(reason(exc))
        return 1
    except LookupError:
        return _unknown_provider(provider)
    print(say("The key for {name} is deleted.", name=provider))
    return 0


def first_cli(provider: str, name: str) -> int:
    """Use one of the keys of a provider before the others."""
    try:
        keys = _keys_of(provider)
        if (there := _called(keys, name)) is None:
            return _no_such_key(provider, keys)
        change_keys(provider, order=[there["id"]])
    except LookupError:
        return _unknown_provider(provider)
    said = "{name} uses this key first now: {key}"
    print(say(said, name=provider, key=_name_of(there)))
    return 0


def rotate_cli(provider: str, on: bool) -> int:
    """Switch on or off that KT goes on with the next key of a provider."""
    try:
        change_keys(provider, rotate=on)
    except LookupError:
        return _unknown_provider(provider)
    said = (
        "KT goes on with the next key of {name} when one is refused."
        if on
        else "KT stays with the first key of {name} when it is refused."
    )
    print(say(said, name=provider))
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
        print(reason(e))
        return 1
    except ValueError as e:
        print(reason(e))
        return 1
    _say_saved(provider)
    print(say("Its models: {command}", command="kt model list"))
    default = f"kt model default {provider}/<model>"
    print(say("Make one the default: {command}", command=default))
    return 0
