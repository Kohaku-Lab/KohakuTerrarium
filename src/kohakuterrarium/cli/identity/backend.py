"""CLI provider/backend management — list/add/edit/delete."""

import asyncio
import sys

from kohakuterrarium.cli.config.prompts import confirm as _confirm
from kohakuterrarium.cli.config.prompts import prompt as _prompt
from kohakuterrarium.cli.config.prompts import prompt_choice as _prompt_choice
from kohakuterrarium.cli.config.prompts import (
    prompt_native_tools as _prompt_native_tools,
)
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import table
from kohakuterrarium.llm.profiles.backends import (
    effective_native_tools,
    is_builtin_backend,
)
from kohakuterrarium.llm.profiles.removal import presets_of
from kohakuterrarium.studio.identity.llm.backends import (
    get_backend,
    list_backend_types,
    list_backends,
    remove_backend,
    save_backend_record,
)
from kohakuterrarium.studio.identity.llm.uses import told
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.wording.language import system_language

look = deferred("kohakuterrarium.studio.setup.connect.look:look")


def list_cli() -> int:
    """List configured LLM provider backends."""
    backends = list_backends()
    if not backends:
        print(say("There is no provider."))
        return 0
    head = ("name", "backend", "belongs to", "its own tools", "address")
    rows = (
        (
            entry["name"],
            entry["backend_type"],
            entry.get("provider_name") or "-",
            ",".join(sorted(entry.get("provider_native_tools") or [])) or "-",
            entry["base_url"],
        )
        for entry in sorted(backends, key=lambda b: b["name"])
    )
    print("\n".join(table(map(say, head), rows)))
    return 0


def add_or_update_cli(name: str | None = None) -> int:
    """Interactively add or update an LLM provider backend."""
    existing = get_backend(name) if name else None
    backend_name = name or _prompt(say("Name of the provider"))
    if not backend_name:
        print(say("A name is required."))
        return 1
    backend_type = _prompt_choice(
        say("Backend type"),
        [one["name"] for one in list_backend_types()],
        existing.backend_type if existing else "openai",
    )
    provider_name = _prompt(
        say("Whose tools it knows (the name of a provider)"),
        existing.provider_name if existing and existing.provider_name else backend_name,
    )
    native_tools = _prompt_native_tools(
        effective_native_tools(existing) if existing else []
    )
    try:
        save_backend_record(
            name=backend_name,
            backend_type=backend_type,
            base_url=_prompt(say("Base URL"), existing.base_url if existing else ""),
            api_key_env=_prompt(
                say("API key env"), existing.api_key_env if existing else ""
            ),
            provider_name=provider_name.strip(),
            provider_native_tools=native_tools,
        )
    except ValueError as e:
        print(reason(e))
        return 1
    print(say("Saved provider: {name}", name=backend_name))
    print_look(backend_name)
    return 0


def print_look(name: str, model: str = "") -> None:
    """Print whether the address, the key and ``model`` of a provider are right."""
    seen = asyncio.run(look(name, model, system_language()))
    if seen is not None:
        print(". ".join(filter(None, (seen["title"], seen["cause"]))))


def _tell_unknown(name: str) -> None:
    there = ", ".join(sorted(entry["name"] for entry in list_backends()))
    unknown = "There is no provider '{name}'. There are: {names}"
    print(say(unknown, name=name, names=there))


def delete_cli(name: str, presets: bool | None = None) -> int:
    """Delete a configured LLM provider backend.

    ``presets`` says whether its presets go too; without it a terminal is asked.
    """
    backend = get_backend(name)
    own = presets_of(name) if backend and not is_builtin_backend(backend) else []
    if presets is None and own and is_terminal(sys.stdin):
        print(say("Models of {name}: {models}", name=name, models=", ".join(own)))
        presets = _confirm(say("Delete them too?"))
    try:
        deleted = remove_backend(name, bool(presets))
    except ValueError as e:
        print(reason(e))
        return 1
    if not deleted:
        _tell_unknown(name)
        return 1
    print(say("Deleted provider: {name}", name=name))
    for line in told(deleted):
        print(line)
    return 0
