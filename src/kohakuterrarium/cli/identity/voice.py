"""``kt config voice``: the model that writes down what is said, and the user's words."""

import asyncio
from typing import Any

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import cells
from kohakuterrarium.llm.voice.choice import HERE
from kohakuterrarium.llm.voice.local.place import PLACE
from kohakuterrarium.studio.identity.llm.voice import (
    add_model,
    change_model,
    change_words,
    delete,
    remove_model,
    settings_payload,
    words_of,
)

_MB = 1024 * 1024


def voice_cli(args: Any) -> int:
    """Do what the words after ``kt config voice`` say."""
    try:
        match getattr(args, "config_voice_command", None) or "show":
            case "list":
                return _list(args.all)
            case "set":
                change_model("" if args.model == "default" else args.model)
            case "words":
                return _words(args.words, args.remove)
            case "download":
                return _download(args.name.removeprefix(f"{HERE}/"))
            case "add":
                row = add_model(args.provider, args.model)
                print(say("Model for speech added: {name}", name=row["selector"]))
                return 0
            case "delete":
                return _delete(args.name)
    except (ValueError, OSError, RuntimeError) as exc:
        print(reason(exc))
        return 1
    return _show()


def _delete(name: str) -> int:
    """A model of this computer, or ``provider/model`` that was added."""
    provider, _, model = name.partition("/")
    if model and provider != HERE:
        if not remove_model(provider, model):
            raise ValueError(f"{name!r} is no model for speech")
    else:
        delete(name.removeprefix(f"{HERE}/"))
    print(say("Model for speech deleted: {name}", name=name))
    return 0


def _show() -> int:
    now = settings_payload()
    model = now["model"]
    if not model:
        usual = now["usual"] or say(
            "none yet: download one, or set the key of a service"
        )
        model = say("default ({model})", model=usual)
    print(f"model: {model}")
    print(f"words: {', '.join(now['words']) or '-'}")
    return 0


def _list(everything: bool) -> int:
    now = settings_payload()
    chosen = now["model"] or now["usual"]
    sizes = {one["selector"]: one for one in now["local"]}
    rows = [
        one
        for one in now["models"]
        if everything or one["available"] or one["own"] or one["selector"] == chosen
    ]
    width = max((cells(one["selector"]) for one in rows), default=0)
    for one in rows:
        gap = " " * (width - cells(one["selector"]))
        star = " *" if one["selector"] == chosen else ""
        file = sizes.get(one["selector"])
        size = f"  {file['size'] // _MB} MB, {file['licence']}" if file else ""
        mark = "✓" if one["available"] else "·"
        print(f"{mark} {one['selector']}{gap}  {one['name']}{size}{star}")
    if not rows:
        print(say("No model for speech is there yet."))
    if not everything:
        command = "kt config voice list --all"
        print(say("Every model of every provider: {command}", command=command))
    return 0


def _words(given: list[str], remove: bool) -> int:
    kept = words_of()
    if given and remove:
        gone = {word.casefold() for word in given}
        kept = change_words([word for word in kept if word.casefold() not in gone])
    elif given:
        kept = change_words([*kept, *given])
    print("\n".join(kept) or say("No words of your own are kept."))
    return 0


def _download(name: str) -> int:
    async def fetch() -> None:
        work = asyncio.create_task(PLACE.fetch(name))
        while not (await asyncio.wait({work}, timeout=1.0))[0]:
            local = settings_payload()["local"]
            now = next((one for one in local if one["id"] == name), None)
            if now is not None:
                done, size = now["done"] // _MB, now["size"] // _MB
                print(f"\r{done} / {size} MB", end="", flush=True)
        print()
        await work

    try:
        asyncio.run(fetch())
    except KeyboardInterrupt:
        print()
        print(say("Stopped. The next download goes on where this one ended."))
        return 1
    print(say("{name} hears on this computer now.", name=name))
    return 0


__all__ = ["voice_cli"]
