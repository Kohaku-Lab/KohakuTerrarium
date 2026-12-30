"""List a provider's current models or save one as a local preset."""

import asyncio
import sys

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.llm.discovery.discovery import discover_models, listed_by
from kohakuterrarium.studio.identity.llm.profiles import save_discovered_model


def models_cli(provider: str, save: str | None = None) -> int:
    try:
        models = asyncio.run(discover_models(provider))
        if save is None:
            for model in models:
                print(f"{model.id}\t{model.name or model.id}")
            if program := listed_by(models):
                print(program, file=sys.stderr)
            if not models:
                print(say("The provider named no models."))
            return 0
        match = next((model for model in models if model.id == save), None)
        if match is None:
            unlisted = "{provider} does not list a model {name}."
            print(say(unlisted, provider=provider, name=save))
            return 1
        preset, created = save_discovered_model(provider, match)
        done = "Saved model: {name}" if created else "It is there already: {name}"
        print(say(done, name=f"{provider}/{preset.name}"))
        return 0
    except ValueError as exc:
        print(reason(exc))
        return 1
