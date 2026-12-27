"""CLI LLM preset management — list/show/add/edit/delete/default."""

from typing import Any

from kohakuterrarium.cli.config.prompts import confirm as _confirm
from kohakuterrarium.cli.config.prompts import format_profile as _format_profile
from kohakuterrarium.cli.config.prompts import prompt as _prompt
from kohakuterrarium.cli.config.prompts import prompt_choice as _prompt_choice
from kohakuterrarium.cli.config.prompts import prompt_int as _prompt_int
from kohakuterrarium.cli.config.prompts import (
    prompt_optional_float as _prompt_optional_float,
)
from kohakuterrarium.cli.config.prompts import (
    prompt_optional_json as _prompt_optional_json,
)
from kohakuterrarium.cli.config.prompts import (
    prompt_variation_groups as _prompt_variation_groups,
)
from kohakuterrarium.cli.identity.backend import print_look
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import cells
from kohakuterrarium.llm.presets.catalog import successor_of
from kohakuterrarium.llm.profiles.backend_registry import model_fields
from kohakuterrarium.llm.profiles.resolve import (
    load_backends,
    unresolved_model,
)
from kohakuterrarium.llm.profiles.takes import takes_of, takes_word, takes_words
from kohakuterrarium.studio.identity.llm.default import (
    get_default,
    resolve_and_set_default,
    set_default,
)
from kohakuterrarium.studio.identity.llm.profiles import (
    get_preset_definition,
    get_profile_for_identifier,
    list_all_models,
    remove_profile,
    save_profile_record,
    split_identifier,
)
from kohakuterrarium.studio.identity.settings import config_paths
from kohakuterrarium.utils.config_dir import to_run

# The fields of a preset that not every provider takes, with their questions.
_ASKED = (
    ("max_output", "Max output", _prompt_int, 16384),
    ("temperature", "Temperature", _prompt_optional_float, None),
    ("reasoning_effort", "Reasoning effort", _prompt, ""),
    ("service_tier", "Service tier", _prompt, ""),
)


def list_cli(include_builtins: bool = False) -> int:
    """List the user's presets and the first ones they can use, or every one."""
    entries = sorted(
        (
            entry
            for entry in list_all_models()
            if include_builtins
            or entry["source"] == "user"
            or entry["is_default"]
            or (entry["available"] and entry["front"])
        ),
        key=lambda entry: (entry["source"] != "user", entry["provider"]),
    )
    print(say("Models are kept in {path}", path=config_paths()["llm_profiles"]))
    print()
    if entries:
        _print_models(entries)
    else:
        print(say("No provider is set up yet, so no model can be used."))
        print(say("Set one up: {command}", command=to_run("kt login")))
    print()
    if not include_builtins:
        command = "kt model list --all"
        print(say("Every model of every provider: {command}", command=command))
    return 0


def _print_models(entries: list[dict[str, Any]]) -> None:
    """One line for each model: usable, name, what the provider calls it, variations."""
    rows = [
        (
            f"{entry['provider']}/{entry['name']}",
            entry["model"],
            ", ".join(sorted(entry.get("variation_groups") or {})),
        )
        for entry in entries
    ]
    names, models = (max(cells(row[column]) for row in rows) for column in (0, 1))
    for entry, (name, model, variations) in zip(entries, rows):
        line = (
            f"{'✓' if entry['available'] else '·'} {name:<{names}}  {model:<{models}}"
        )
        if variations:
            line += f"  @{variations}"
        if entry["is_default"]:
            line += f"  * {say('default')}"
        if entry["successor"]:
            line += f"  ({say('newer: {model}', model=entry['successor'])})"
        if entry.get("provider_missing"):
            line += f"  ({say('its provider is gone')})"
        print(line.rstrip())
    if not all(entry["available"] for entry in entries):
        print()
        print(say("✓ can be used   · its provider has no key yet"))


def show_cli(name: str) -> int:
    """Show one resolved LLM preset."""
    try:
        profile = get_profile_for_identifier(name)
    except ValueError as e:
        print(reason(e))
        return 1
    if not profile:
        print(reason(unresolved_model(name)))
        return 1
    print(_format_profile(profile))
    if newer := successor_of(profile.provider, profile.name):
        print(say("newer: {model}", model=newer))
    return 0


def add_or_update_cli(name: str | None = None) -> int:
    """Interactively add or update an LLM preset."""
    arg_provider, arg_name = split_identifier(name) if name else ("", "")
    existing = None
    if arg_name:
        try:
            existing = get_profile_for_identifier(name or "")
        except ValueError:
            existing = None
    profile_name = arg_name or _prompt(say("Name"))
    if not profile_name:
        print(say("A name is required."))
        return 1

    providers = sorted(load_backends().keys())
    if arg_provider and arg_provider not in providers and not existing:
        arg_provider, profile_name = "", name
    default_prov = arg_provider or (
        existing.provider if existing and existing.provider else providers[0]
    )
    provider_name = _prompt_choice(say("Provider"), providers, default_prov)
    model = _prompt(say("API model name"), existing.model if existing else "")
    if not model:
        print(say("A model is required."))
        return 1

    existing_preset = (
        get_preset_definition(profile_name, provider_name) if profile_name else None
    )

    sent = model_fields(load_backends()[provider_name].backend_type)
    profile = save_profile_record(
        name=profile_name,
        model=model,
        provider=provider_name,
        max_context=_prompt_int(
            say("Max context"), existing.max_context if existing else 128000
        ),
        **{
            field: ask(say(label), now) if field in sent else now
            for field, label, ask, default in _ASKED
            for now in [getattr(existing, field) if existing else default]
        },
        takes=takes_of(
            _prompt_choice(
                "Takes beside text (auto: KT finds out)",
                takes_words(existing_preset.takes if existing_preset else None),
                takes_word(existing_preset.takes if existing_preset else None),
            )
        ),
        extra_body=_prompt_optional_json(
            say("Extra body, as JSON"), existing.extra_body if existing else None
        ),
        variation_groups=_prompt_variation_groups(
            say("Variation groups"),
            existing_preset.variation_groups if existing_preset else None,
        ),
    )
    identifier = f"{profile.provider}/{profile.name}"
    print(say("Saved model: {name}", name=identifier))
    print_look(provider_name, model)
    if _confirm(say("Make it the default model?"), default=False):
        set_default(identifier)
        print(say("Default model: {name}", name=identifier))
    return 0


def delete_cli(name: str) -> int:
    """Delete a user-defined LLM preset after confirmation."""
    try:
        profile = get_profile_for_identifier(name)
    except ValueError as e:
        print(reason(e))
        return 1
    if not profile:
        print(reason(unresolved_model(name)))
        return 1
    identifier = f"{profile.provider}/{profile.name}"
    if not _confirm(say("Delete the model {name}?", name=identifier), default=False):
        print(say("Cancelled."))
        return 0
    if remove_profile(profile.name, profile.provider):
        print(say("Deleted model: {name}", name=identifier))
        return 0
    print(reason(unresolved_model(name)))
    return 1


def default_cli(name: str | None) -> int:
    """Print or update the default model identifier."""
    if not name:
        none = "There is no default model yet. To set one: {command}"
        print(get_default() or say(none, command="kt model default NAME"))
        return 0
    identifier, error = resolve_and_set_default(name)
    if error:
        print(reason(error))
        return 1
    print(say("Default model: {name}", name=identifier))
    return 0
