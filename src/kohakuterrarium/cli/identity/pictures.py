"""``kt config pictures``: which model draws for every creature, and the user's own ones."""

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import cells
from kohakuterrarium.llm.pictures.choice import CREATURE_DECIDES
from kohakuterrarium.studio.identity.llm.pictures import (
    add_model,
    change_settings,
    remove_model,
    settings_payload,
)


def show_cli() -> int:
    """Print the model that draws, and how many of the last pictures go along."""
    now = settings_payload()
    model = now["model"]
    if not model:
        usual = now["usual"] or say("none is signed in to or has a key")
        model = say("default ({model})", model=usual)
    print(f"model: {model}")
    last = now["last_pictures"]
    print(
        f"last_pictures: {say('the creature decides') if last == CREATURE_DECIDES else last}"
    )
    return 0


def list_cli(everything: bool = False) -> int:
    """List the models that can draw now and the user's own, or every one."""
    now = settings_payload()
    chosen = now["model"] or now["usual"]
    rows = [
        one
        for one in now["models"]
        if everything or one["available"] or one["own"] or one["selector"] == chosen
    ]
    width = max((cells(one["selector"]) for one in rows), default=0)
    for one in rows:
        mark = "✓" if one["available"] else "·"
        gap = " " * (width - cells(one["selector"]))
        star = " *" if one["selector"] == chosen else ""
        print(f"{mark} {one['selector']}{gap}  {one['name']}{star}")
    if not rows:
        print(say("No service that draws is signed in or has a key."))
    if not everything:
        command = "kt config pictures list --all"
        print(say("Every model of every provider: {command}", command=command))
    return 0


def set_cli(field: str, value: str) -> int:
    """Set ``model`` or ``last_pictures``; ``default`` brings the default back."""
    wanted: str | int | None = None if value == "default" else value
    if field == "last_pictures" and value.isdecimal():
        wanted = int(value)
    try:
        change_settings({field: wanted})
    except ValueError as exc:
        print(reason(exc))
        return 1
    return show_cli()


def add_cli(provider: str, model: str, form: str) -> int:
    """Add a model that is not in the list to a provider."""
    try:
        added = add_model(provider, model, form)
    except ValueError as exc:
        print(reason(exc))
        return 1
    print(say("Picture model added: {name}", name=added["selector"]))
    return 0


def delete_cli(provider: str, model: str) -> int:
    """Take a model of the user's own out of the list."""
    name = f"{provider}/{model}"
    if not remove_model(provider, model):
        print(say("You added no such picture model: {name}", name=name))
        return 1
    print(say("Picture model removed: {name}", name=name))
    return 0
