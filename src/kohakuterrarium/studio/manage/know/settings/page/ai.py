"""Providers, models and MCP servers."""

from collections import defaultdict
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.pictures.choice import (
    CREATURE_DECIDES,
    get_last_pictures,
    get_picture_model,
    list_pictures,
    usual,
)
from kohakuterrarium.llm.presets.own_prices import known_price
from kohakuterrarium.llm.profiles.backends import is_subscription
from kohakuterrarium.llm.profiles.compaction.idle import get_compact_when_idle
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
from kohakuterrarium.llm.profiles.outage import outage_policy
from kohakuterrarium.llm.profiles.resolve import list_all
from kohakuterrarium.llm.presets.usable import with_options
from kohakuterrarium.llm.voice.choice import get_voice_model
from kohakuterrarium.llm.voice.choice import list_models as list_voice_models
from kohakuterrarium.llm.voice.choice import usual as usual_voice
from kohakuterrarium.studio.identity.api_keys import key_provider_names
from kohakuterrarium.studio.identity.llm.backends import list_backends
from kohakuterrarium.studio.identity.llm.default import get_default
from kohakuterrarium.studio.identity.llm.voice import local_models
from kohakuterrarium.studio.identity.mcp.servers import load_servers
from kohakuterrarium.studio.manage.know.settings.entry import (
    ACCESS,
    Here,
    counted,
    is_set,
    setting,
)
from kohakuterrarium.studio.manage.know.settings.write import (
    brought,
    outage,
    running,
    voice,
)
from kohakuterrarium.studio.manage.know.settings.write.kinds import address_of


def _signs_in(provider: dict[str, Any]) -> bool:
    """Whether a provider is used with the login of a subscription."""
    kind = provider["backend_type"]
    return kind == "grok-subscription" or (
        kind == "codex" and not provider["api_key_env"]
    )


def _subscriptions(here: Here) -> str:
    rows = [row for row in list_backends() if _signs_in(row)]
    return ", ".join(
        f"{row['name']} {'signed in' if row['available'] else 'not signed in'}"
        for row in rows
    )


def _keys(here: Here) -> str:
    known = {row["name"]: row for row in list_backends()}
    have = [
        name
        for name in key_provider_names()
        if name in known and (known[name]["has_token"] or known[name]["available"])
    ]
    missing = [name for name in key_provider_names() if name not in have]
    return f"{is_set(True)} for {counted(have) or 'none'}; {is_set(False)} for " + (
        counted(missing) or "none"
    )


def _of_packages(here: Here) -> str:
    rows = [row for row in list_backends() if row["source"] == "package"]
    return counted([f"{r['name']} (from {r['package']})" for r in rows]) or "none"


def _own_providers(here: Here) -> str:
    rows = [row for row in list_backends() if row["source"] == "user"]
    return counted([_provider(row) for row in rows]) or "none"


def _outages(here: Here) -> str:
    told = [f"{n} {outage.in_words(outage_policy(n))}" for n in outage.usable()]
    return "; ".join(told) or "no provider can be used yet"


def _provider(row: dict[str, Any]) -> str:
    unneeded = row["available"] and not row["has_token"]
    key = "not needed" if unneeded else is_set(row["has_token"])
    return f"{row['name']} at {address_of(row['base_url'])}, key {key}"


def _models(here: Here) -> str:
    rows = list_all()
    default = get_default() or "none"
    works = sum(row["available"] for row in rows)
    own = sum(row["source"] == "user" for row in rows)
    state = next(
        (
            ("usable" if r["available"] else _why_not(r))
            for r in rows
            if r["is_default"]
        ),
        "no model has this name" if default != "none" else "",
    )
    default += f" ({state})" if state else ""
    return f"default {default}; {works} of {len(rows)} usable, {own} saved by the user"


def _compactions(here: Here) -> str:
    tokens = get_compact_when_idle()
    idle = f"from {tokens} tokens on" if tokens else "off"
    return f"{_compaction_model()}; while a creature is idle: {idle}"


def _pictures(here: Here) -> str:
    chosen, first = get_picture_model(), usual()
    last = get_last_pictures()
    going = "as each creature decides" if last == CREATURE_DECIDES else str(last)
    if chosen:
        works = {one.selector for one in list_pictures() if one.available}
        said = chosen if chosen in works else f"{chosen} (not usable now)"
    else:
        said = f"none chosen, so {first} draws" if first else "no service that draws"
    return f"{said}; last pictures that go along: {going}"


def _picture_models(here: Here) -> list[str]:
    """Every picture model by provider, with whether it can be used."""
    groups: dict[str, list[str]] = defaultdict(list)
    usable = {}
    for one in list_pictures():
        usable.setdefault(one.provider, one.available)
        groups[one.provider].append(one.model)
    return [
        f"{provider} ({'usable' if usable[provider] else 'no sign-in or key'}): "
        + ", ".join(names)
        for provider, names in groups.items()
    ]


def _voice_model(here: Here) -> str:
    chosen, usual_one = get_voice_model(), usual_voice()
    if chosen:
        return f"{chosen} writes down what the user says"
    if usual_one:
        return f"none chosen, so {usual_one} writes down what the user says"
    return "no model for speech yet"


def _voice_models(here: Here) -> list[str]:
    """Every model for speech, with whether it can be used."""
    sizes = {one["selector"]: one for one in local_models()}
    lines = []
    for one in list_voice_models():
        file = sizes.get(one.selector)
        why = "" if one.model.ready else " (no key)"
        if file and not one.model.ready:
            why = f" (to download, {file['size'] // 1024**2} MB)"
        lines.append(f"{one.selector}{why}")
    return lines


def _compaction_model() -> str:
    model = get_compact_model()
    if not model:
        return "the creature's own model"
    rows = {f"{row['provider']}/{row['name']}": row for row in list_all()}
    row = rows.get(model.partition("@")[0])
    if row is None:
        return f"{model} (no model has this name)"
    return f"{model} ({'usable' if row['available'] else _why_not(row)})"


def _why_not(row: dict[str, Any]) -> str:
    if row.get("provider_missing"):
        return f"not usable: provider {row['provider']} does not exist"
    if row["backend_type"] in ("codex", "grok-subscription"):
        return f"not usable: not signed in to {row['provider']}"
    return f"not usable: no key for {row['provider']}"


def _by_provider(
    rows: list[dict[str, Any]], *, options: bool = False
) -> dict[tuple[str, str], list[str]]:
    groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row in rows:
        state = "usable" if row["available"] else _why_not(row)
        mark = " (saved by the user)" if row["source"] == "user" else ""
        name = with_options(row["name"], row["variation_groups"] if options else {})
        groups[row["provider"], state].append(name + mark + _price(row))
    order = sorted(groups.items(), key=lambda one: (one[0][1] != "usable", one[0]))
    return dict(order)


def _price(row: dict[str, Any]) -> str:
    """What a model costs for input and output, when that is known."""
    price = known_price(row["model"], row["provider"], row["name"])
    now = price.at() if price and not is_subscription(row["provider"]) else None
    own = " by the user" if price and price.is_own else ""
    return f" ${now.input:g}/${now.output:g}{own}" if now else ""


_PRICES = "Behind a name: US dollars for a million tokens read / written."

_OPTIONS = (
    "What may follow a name stands in brackets, one value for each: "
    "provider/name@reasoning=high."
)


def _models_there(here: Here) -> list[str]:
    """The models that can be used; of the others only how many there are."""
    lines, locked = [_PRICES], []
    rows = list_all()
    front = _by_provider([row for row in rows if row["front"]])
    for (provider, state), names in _by_provider(rows).items():
        if state == "usable":
            first = front.get((provider, state), [])
            more = f" and {len(names) - len(first)} more" * (len(names) > len(first))
            lines.append(f"{provider}: {', '.join(first)}{more}")
        else:
            locked.append(f"{provider} ({len(names)}, {state})")
    if locked:
        lines.append(f"Others: {'; '.join(locked)}")
    return [*lines, "All of one provider: kt_look at='settings/models/PROVIDER'"]


def _models_of(here: Here, provider: str) -> list[str]:
    rows = list_all()
    of_it = [row for row in rows if row["provider"] == provider]
    if not of_it:
        there = ", ".join(sorted({row["provider"] for row in rows}))
        raise NotFoundError(f"No provider {provider!r} has a model; there are: {there}")
    groups = _by_provider(of_it, options=True).items()
    return [
        _PRICES,
        _OPTIONS,
        *(f"{who}, {state}: {', '.join(n)}" for (who, state), n in groups),
    ]


def _mcp(here: Here) -> str:
    return counted([server["name"] for server in load_servers()]) or "none"


def _mcp_servers(here: Here) -> list[str]:
    lines = []
    for server in load_servers():
        by = server.get("transport") or "stdio"
        where = f" at {address_of(server['url'])}" if server.get("url") else ""
        secrets = len(server.get("env") or {}) + len(server.get("headers") or {})
        more = f", {secrets} variables or headers set" if secrets else ""
        lines.append(f"{server['name']}: {by}{where}{more}")
    return lines


ENTRIES = (
    setting(
        "providers",
        "subscriptions",
        "Sign in with a ChatGPT (Codex) or Grok subscription instead of a key.",
        _subscriptions,
        "models-and-keys",
        words=("login", "chatgpt", "oauth"),
        by_user=ACCESS,
    ),
    setting(
        "providers",
        "keys",
        "API keys of the companies KT knows, each by its name on that page. A provider "
        "can have several, used in their order: one that is spent, limited or refused is "
        "passed over.",
        _keys,
        "models-and-keys",
        words=("api key", "openai", "anthropic", "gemini", "several keys", "quota"),
        by_user=ACCESS,
    ),
    setting(
        "providers",
        "package-providers",
        "Providers that came with an installed package.",
        _of_packages,
        "models-and-keys",
        by_user=ACCESS,
    ),
    setting(
        "providers",
        "own-providers",
        "Any other server with an OpenAI or Anthropic compatible API, also a local one.",
        _own_providers,
        "models-and-keys",
        words=("ollama", "vllm", "custom", "local model"),
        by_user=ACCESS,
    ),
    setting(
        "providers",
        "service-outage",
        "What a creature does when the service of its model does not answer: it waits "
        "and asks again, for each provider.",
        _outages,
        "models-and-keys",
        words=("retry", "overloaded", "timeout", "rate limit", "connection"),
        matters_in=("creatures",),
        write=outage.OUTAGE,
    ),
    setting(
        "models",
        "models",
        "The model new creatures use, and all the models to choose from.",
        _models,
        "models-and-keys",
        more=_models_there,
        part=_models_of,
        words=("default model", "preset", "add a model", "reasoning effort", "price"),
        matters_in=("cost", "creatures"),
        write=running.MODELS,
        cards=("default-model", "gone-models", "locked-models"),
    ),
    setting(
        "models",
        "compaction-model",
        "The model that summarizes older messages when a conversation gets long, and "
        "whether an idle conversation is summarized before the provider's cache of it "
        "runs out. A creature may say otherwise.",
        _compactions,
        "cost",
        words=("compact", "summary", "cheap", "context", "idle", "cache"),
        matters_in=("cost",),
        write=running.COMPACTIONS,
        cards=("compact-idle",),
    ),
    setting(
        "models",
        "picture-model",
        "The model that draws when a creature makes a picture, and how many of the last "
        "pictures go along with each request.",
        _pictures,
        "models-and-keys",
        more=_picture_models,
        words=("image", "image_gen", "draw", "nano banana", "gpt-image", "reference"),
        matters_in=("cost", "creatures"),
        write=running.PICTURES,
    ),
    setting(
        "models",
        "voice-model",
        "The model that writes down what people say with the microphone of a message box.",
        _voice_model,
        "voice",
        more=_voice_models,
        words=("speech", "microphone", "dictation", "whisper", "transcribe"),
        matters_in=("cost",),
        write=voice.MODEL,
    ),
    setting(
        "mcp",
        "mcp",
        "MCP servers every creature can use.",
        _mcp,
        "mcp",
        more=_mcp_servers,
        words=("tools", "connect"),
        write=brought.MCP,
        cards=("mcp-servers",),
    ),
)

__all__ = ["ENTRIES"]
