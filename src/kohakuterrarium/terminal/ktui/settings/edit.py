"""Creating and editing configuration from ``/config`` and the Settings page, through the
same functions as ``kt config``, kt-cli's settings and the web settings page:

* **Providers**: add (name, backend type, base URL, key variable), edit, delete (built-in
  ones are read only); signing in is ``sign_in.py``.
* **Models**: add or edit a preset (name, provider, model id, context and output sizes,
  what its provider sends of output size, temperature, reasoning effort and service
  tier, and what the user pays), delete one of yours, make one the default.
* **MCP servers**: add (pasted or field by field), edit, test, delete.
* **Drives**: create a drive with a goal for the focused creature.

Each entry opens a menu of its actions, then a form (``forms.py``).
"""

import asyncio
import re
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm, Picker, Prompt

from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.settings.look import tell_look
from kohakuterrarium.terminal.ktui.models.offers import model_label
from kohakuterrarium.terminal.ktui.pages.settings.options import parse
from kohakuterrarium.terminal.ktui.words import many, reason_of, said_by_server, say
from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.llm.discovery.discovery import (
    discover_models,
    listed_by,
    supports_discovery,
)
from kohakuterrarium.llm.presets.prices import price_of
from kohakuterrarium.llm.profiles.efforts import REASONING_ORDER
from kohakuterrarium.llm.profiles.backend_registry import MODEL_FIELDS, model_fields
from kohakuterrarium.llm.profiles.backends import is_builtin_backend
from kohakuterrarium.llm.profiles.outage import outage_policy, save_outage
from kohakuterrarium.llm.profiles.removal import presets_of
from kohakuterrarium.llm.profiles.resolve import (
    delete_profile,
    load_backends,
    load_presets,
    save_backend,
    save_profile,
)
from kohakuterrarium.llm.profiles.takes import takes_of, takes_word, takes_words
from kohakuterrarium.llm.profiles.types import (
    PRICE_PARTS,
    LLMBackend,
    LLMPreset,
    price_in,
)
from kohakuterrarium.llm.recovery.outage import LIMITS, OutagePolicy
from kohakuterrarium.mcp.entry.pasted import Blank
from kohakuterrarium.mcp.transports import MCP_TRANSPORT_CHOICES
from kohakuterrarium.studio.identity.api_keys import (
    get_existing_key,
    key_provider_names,
)
from kohakuterrarium.studio.identity.llm.backends import (
    list_backend_types,
    remove_backend,
)
from kohakuterrarium.studio.identity.llm.default import resolve_and_set_default
from kohakuterrarium.studio.identity.llm.profiles import save_discovered_model
from kohakuterrarium.studio.identity.llm.uses import told
from kohakuterrarium.studio.identity.mcp.form import (
    fields_of,
    offered,
    save_all,
    server_from,
)
from kohakuterrarium.studio.identity.mcp.managed import try_server
from kohakuterrarium.studio.identity.mcp.servers import delete_server, load_servers
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

ProviderKeyList = deferred(
    "kohakuterrarium.terminal.ktui.settings.keys:ProviderKeyList"
)

logger = get_logger(__name__)

ADD_PROVIDER = "cfg:provider:"
TRANSPORTS = list(MCP_TRANSPORT_CHOICES)
EFFORTS = ["", *(level for level in REASONING_ORDER if level != "off")]


def model_rows() -> list[dict]:
    providers = load_backends()
    rows = [
        {
            "label": f"{provider}/{name}" if provider else name,
            "detail": one_line(preset.model, 40)
            + ("" if provider in providers else say(" · its provider is gone")),
            "value": f"cfg:model:{provider}/{name}",
        }
        for (provider, name), preset in sorted(load_presets().items())
    ]
    rows.append(
        {
            "label": say("Browse provider models"),
            "value": "cfg:catalog:",
            "tone": "info",
        }
    )
    rows.append({"label": say("+ add a model"), "value": "cfg:model:", "tone": "info"})
    return rows


def mcp_rows() -> list[dict]:
    rows = [
        {
            "label": s.get("name", "?"),
            "detail": " · ".join(
                str(p)
                for p in (s.get("transport", "stdio"), s.get("command") or s.get("url"))
                if p
            ),
            "value": f"cfg:mcp:{s.get('name', '')}",
        }
        for s in load_servers()
    ]
    rows.append(
        {"label": say("+ add an MCP server"), "value": "cfg:mcp:", "tone": "info"}
    )
    return rows


# what the number fields of a provider that does not answer take
_OUTAGE = {
    name: {
        "type": "int" if name == "tries" else "number",
        "min": int(low),
        "max": int(high),
        "default": getattr(OutagePolicy(), name),
    }
    for name, (low, high) in LIMITS.items()
}


def _number(text: str) -> float | None:
    """An optional number; raises ``ValueError`` for what is none."""
    return float(text) if text.strip() else None


async def _check_model(values: dict[str, str]) -> dict[str, str]:
    """Why the answers of the model form are not taken, by field."""
    wrong = {k: say("is needed") for k in ("name", "model") if not values[k].strip()}
    for size in ("max_context", "max_output"):
        if not values.get(size, "0").strip().isdecimal():
            wrong[size] = say("takes a whole number")
    wrong |= _check_number(values, "temperature", say("takes a number"))
    return wrong | _check_price(values)


def _check_price(values: dict[str, str]) -> dict[str, str]:
    """Why the price is not taken, by field."""
    try:
        price = _price_of(values["price"])
    except ValueError:
        return {"price": say("takes {example}", example=_PRICE_EXAMPLE)}
    if price is not None and price_in(price) != price:
        return {"price": say("takes {example}", example=_PRICE_EXAMPLE)}
    return {}


def _price_line(price: Callable[[str], float | None]) -> str:
    """The parts of a price in one line, a dash for a missing one before another."""
    parts = [price(part) for part in PRICE_PARTS]
    while parts and parts[-1] is None:
        parts.pop()
    return " / ".join("-" if one is None else f"{one:g}" for one in parts)


def _price_field(preset: LLMPreset | None) -> dict[str, Any]:
    """The field for what the user pays; its hint has the price that KT knows."""
    known = price_of(preset.model) if preset else None
    usual = _price_line(partial(getattr, known.rates)) if known else ""
    parts = say(
        "input / output / cached input / writing to the cache, dollars per million"
    )
    return {
        "name": "price",
        "label": say("Price"),
        "value": _price_line(((preset.price if preset else None) or {}).get),
        "hint": say("empty: {price}", price=usual) + f" ({parts})" if usual else parts,
    }


def _price_of(text: str) -> dict[str, float] | None:
    """The price in a line of the model form, None when it is empty."""
    parts = [one for one in re.split(r"[\s/;]+|,\s+", text.strip()) if one]
    if len(parts) > len(PRICE_PARTS):
        raise ValueError(text)
    given = {
        part: float(one.replace(",", "."))
        for part, one in zip(PRICE_PARTS, parts)
        if one != "-"
    }
    return given or None


async def _check_server(values: dict[str, str]) -> dict[str, str]:
    wrong = {} if values["name"].strip() else {"name": say("is needed")}
    what = "command" if values.get("transport") == "stdio" else "url"
    if not values.get(what, "").strip():
        wrong[what] = say("is needed")
    for key, example in (("env", "KEY=value"), ("headers", '"Name: value"')):
        try:
            server_from({key: values.get(key, ""), "transport": _KIND_WITH[key]})
        except ValueError:
            wrong[key] = say("takes {example}", example=example)
    return wrong | _check_number(values, "connect_timeout", say("takes seconds"))


# input / output / cached input
_PRICE_EXAMPLE = "0.4 / 1.2 / 0.1"
# a transport whose form has the field
_KIND_WITH = {"env": "stdio", "headers": "sse"}


def _blank_name(blank: Blank) -> str:
    """How a form calls a place that a README leaves open."""
    return blank.key if blank.field in ("env", "headers") else blank.field


def _check_number(values: dict[str, str], name: str, why: str) -> dict[str, str]:
    try:
        _number(values.get(name, ""))
    except ValueError:
        return {name: why}
    return {}


class ConfigEdit:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def act(self, what: str) -> None:
        """``<kind>:<name>`` from a settings row (an empty name adds one)."""
        kind, _, name = what.partition(":")
        try:
            match kind:
                case "provider":
                    await self.provider(name)
                case "catalog":
                    await self.browse_models()
                case "model":
                    await self.model(name)
                case "mcp":
                    await self.mcp(name)
                case "goal":
                    await self.shell.chrome.pages.work.new_goal()
        except Exception as exc:
            logger.warning("ktui config edit failed", kind=kind, error=str(exc))
            why = " ".join(reason_of(exc).split("\n"))
            self.shell.app.notify(f"{say(kind)}: {one_line(why, 300)}", "error")

    async def _menu(self, title: str, actions: list[tuple[str, str]]) -> str | None:
        items = [{"label": label, "value": value} for value, label in actions]
        answer = await self.shell.panel(Picker(items=items, title=title))
        return str(answer) if answer else None

    # -- providers ------------------------------------------------------

    async def provider(self, name: str) -> str | None:
        """Edits ``name``, or adds one and asks for its key; the name saved."""
        shell = self.shell
        backend = load_backends().get(name) if name else None
        if backend is not None:
            built_in = is_builtin_backend(backend)
            actions = [
                ("login", say("sign in / set the key")),
                ("outage", say("when it does not answer…")),
            ]
            if name in key_provider_names():
                actions.insert(1, ("keys", say("its keys…")))
            if not built_in:
                actions += [("edit", say("edit")), ("delete", say("delete"))]
            choice = await self._menu(say("Provider {name}", name=name), actions)
            if choice == "login":
                await shell.sign_in.provider(name)
                return None
            if choice == "keys":
                await ProviderKeyList(shell).open(name)
                return None
            if choice == "outage":
                await self._outage(name)
                return None
            if choice == "delete":
                await self._delete_provider(name)
                return None
            if choice != "edit":
                return None

        async def check(values: dict[str, str]) -> dict[str, str]:
            new = values["name"].strip()
            why = ""
            if not new or " " in new:
                why = say("needs a name without spaces")
            elif backend is None and new in load_backends():
                why = say("is taken by another provider")
            elif backend is not None and new != name:
                why = say("stays as it is: delete the provider and add a new one")
            return {"name": why} if why else {}

        values = await shell.forms.ask(
            say("Edit provider") if backend else say("Add provider"),
            [
                {
                    "name": "name",
                    "label": say("Name"),
                    "value": name,
                    "hint": say("unique id, no spaces"),
                },
                {
                    "name": "backend_type",
                    "label": say("Backend type"),
                    "control": "select",
                    "options": [row["name"] for row in list_backend_types()],
                    "value": backend.backend_type if backend else "openai",
                },
                {
                    "name": "base_url",
                    "label": say("Base URL"),
                    "value": backend.base_url if backend else "",
                    "hint": "https://api.example.com/v1",
                },
                {
                    "name": "api_key_env",
                    "label": say("API key variable"),
                    "value": backend.api_key_env if backend else "",
                    "hint": say("optional, e.g. MY_API_KEY"),
                },
            ],
            check,
        )
        if not values:
            return None
        new = values["name"].strip()
        kind = values["backend_type"]
        save_backend(
            (backend or LLMBackend(new, kind)).edited(
                kind, values["base_url"].strip(), values["api_key_env"].strip()
            ),
            preserve_api_dialect=True,
        )
        shell.app.notify(say("provider {new} saved", new=new), "success")
        keyless = backend is None and not get_existing_key(new)
        if not (keyless and await shell.sign_in.key(new)):
            shell.spawn(tell_look(shell, new))
        return new

    async def _outage(self, name: str) -> None:
        """Whether creatures wait while the provider does not answer, and how long."""
        now = outage_policy(name)

        def waits(values: dict[str, str]) -> bool:
            return values["enabled"] == "on"

        fields = [
            {
                "name": "enabled",
                "label": say("Wait and ask again"),
                "control": "select",
                "options": [{"label": say(o), "value": o} for o in ("on", "off")],
                "value": "on" if now.enabled else "off",
            },
            {
                "name": "tries",
                "label": say("Tries"),
                "value": str(now.tries),
                "hint": say("0: without end"),
                "when": waits,
            },
            {
                "name": "first_wait",
                "label": say("First wait"),
                "value": f"{now.first_wait:g}",
                "hint": say("seconds; each later wait is longer"),
                "when": waits,
            },
        ]

        async def save(values: dict[str, str]) -> dict[str, str]:
            given: dict[str, Any] = {"enabled": waits(values)}
            for key, spec in _OUTAGE.items():
                try:
                    if key in values:
                        given[key] = parse(spec, values[key])
                except ValueError as exc:
                    return {key: str(exc)}
            await asyncio.to_thread(save_outage, name, given)
            return {}

        title = say("When {name} does not answer", name=name)
        if await self.shell.forms.ask(title, fields, save) is not None:
            told = say("{name}: saved, from the next fault on", name=name)
            self.shell.app.notify(told, "success")

    async def _delete_provider(self, name: str) -> None:
        """Ask, with its models by name and as a choice when it has any."""
        shell = self.shell
        own = await asyncio.to_thread(presets_of, name)
        if own:
            with_them = many(
                len(own),
                "delete the provider and its model too",
                "delete the provider and its {n} models too",
            )
            choice = await self._menu(
                say(
                    "Delete provider {name}? Its models: {models}",
                    name=name,
                    models=", ".join(own),
                ),
                [
                    ("provider", say("delete the provider, keep the models")),
                    ("presets", with_them),
                    ("no", say("cancel")),
                ],
            )
            if choice not in ("provider", "presets"):
                return
        else:
            choice = "provider"
            if not await shell.panel(
                Confirm(question=say("Delete provider {name}?", name=name))
            ):
                return
        deleted = await asyncio.to_thread(remove_backend, name, choice == "presets")
        if deleted is None:
            shell.app.notify(
                say("provider {name} is not there any more", name=name), "error"
            )
            return
        shell.app.notify(
            " ".join([say("provider {name} deleted.", name=name), *told(deleted, say)]),
            "warning" if deleted.without_model else "success",
            10 if told(deleted) else 3,
        )

    # -- models ---------------------------------------------------------

    async def browse_models(self) -> None:
        shell = self.shell
        backends = await asyncio.to_thread(load_backends)
        choices = [
            (name, name)
            for name, backend in backends.items()
            if supports_discovery(backend)
        ]
        provider = await self._menu(
            say("Browse provider models · choose provider"), choices
        )
        if not provider:
            return
        models = await discover_models(provider)
        if not models:
            shell.app.notify(
                say("{provider} returned no models", provider=provider), "info"
            )
            return
        by_id = {model.id: model for model in models}
        items = [
            {
                "label": model_label(m.name, m.id),
                "value": m.id,
            }
            for m in models
        ]
        whence = " · ".join(filter(None, (provider, listed_by(models))))
        selected = await shell.panel(
            Picker(
                items=items,
                title=say("Models · {provider}", provider=whence),
                placeholder=say("Filter by name or ID"),
            )
        )
        if selected not in by_id:
            return
        preset, created = await asyncio.to_thread(
            save_discovered_model, provider, by_id[selected]
        )
        shell.app.notify(
            say(
                (
                    say("Saved {provider}/{name}")
                    if created
                    else say("Already there: {provider}/{name}")
                ),
                provider=provider,
                name=preset.name,
            ),
            "success",
        )

    async def model(self, key: str) -> None:
        shell = self.shell
        provider, _, name = key.partition("/")
        preset = load_presets().get((provider, name)) if key else None
        if preset is not None:
            choice = await self._menu(
                say("Model {key}", key=key),
                [
                    ("default", say("make it the default")),
                    ("edit", say("edit")),
                    ("delete", say("delete")),
                ],
            )
            if choice == "default":
                identifier, error = resolve_and_set_default(key)
                shell.app.notify(
                    error or say("default model: {identifier}", identifier=identifier),
                    "error" if error else "success",
                )
                return
            if choice == "delete":
                if await shell.panel(
                    Confirm(question=say("Delete model {key}?", key=key))
                ):
                    delete_profile(name, provider)
                    shell.app.notify(say("model {key} deleted", key=key), "success")
                return
            if choice != "edit":
                return
        backends = load_backends()

        def sent(field: str) -> Callable[[dict[str, str]], bool]:
            """Whether the chosen provider sends ``field``; one that is gone may."""

            def when(values: dict[str, str]) -> bool:
                backend = backends.get(values["provider"])
                return backend is None or field in model_fields(backend.backend_type)

            return when

        values = await shell.forms.ask(
            say("Edit model") if preset else say("Add model"),
            [
                {
                    "name": "name",
                    "label": say("Name"),
                    "value": name,
                    "hint": say("e.g. my-gpt"),
                },
                {
                    "name": "provider",
                    "label": say("Provider"),
                    "control": "select",
                    "options": sorted(backends),
                    "value": provider or min(backends, default=""),
                },
                {
                    "name": "model",
                    "label": say("Model id"),
                    "value": preset.model if preset else "",
                    "hint": say("what the provider calls it"),
                },
                {
                    "name": "max_context",
                    "label": say("Context window"),
                    "value": str(preset.max_context if preset else 256000),
                },
                {
                    "name": "max_output",
                    "when": sent("max_output"),
                    "label": say("Max output"),
                    "value": str(preset.max_output if preset else 65536),
                },
                {
                    "name": "temperature",
                    "when": sent("temperature"),
                    "label": say("Temperature"),
                    "value": (
                        ""
                        if not preset or preset.temperature is None
                        else str(preset.temperature)
                    ),
                    "hint": say("empty: the provider's"),
                },
                {
                    "name": "reasoning_effort",
                    "when": sent("reasoning_effort"),
                    "label": say("Reasoning effort"),
                    "control": "select",
                    "options": EFFORTS,
                    "value": preset.reasoning_effort if preset else "",
                },
                {
                    "name": "service_tier",
                    "when": sent("service_tier"),
                    "label": say("Service tier"),
                    "value": preset.service_tier if preset else "",
                    "hint": "default / priority / flex",
                },
                {
                    "name": "takes",
                    "label": say("Takes beside text"),
                    "control": "select",
                    "options": takes_words(preset.takes if preset else None),
                    "value": takes_word(preset.takes if preset else None),
                    "hint": say("auto: KT finds out"),
                },
                _price_field(preset),
            ],
            _check_model,
        )
        if not values:
            return
        new, to = values["name"].strip(), values["provider"]
        given = {k: values[k].strip() for k in MODEL_FIELDS if k in values}
        if "max_output" in given:
            given["max_output"] = int(given["max_output"])
        if "temperature" in given:
            given["temperature"] = _number(given["temperature"])
        updated = replace(
            preset or LLMPreset(new, ""),
            name=new,
            model=values["model"].strip(),
            provider=to,
            max_context=int(values["max_context"]),
            takes=takes_of(values["takes"]),
            price=_price_of(values["price"]),
            **given,
        )
        if backends[to].backend_type != "openai":
            updated.api_dialect = None
        same = preset is None or (to, new) == (provider, name)
        save_profile(updated, preserve_api_dialect=same)
        shell.app.notify(
            say(
                "model {provider}/{name} saved",
                provider=updated.provider,
                name=updated.name,
            ),
            "success",
        )
        shell.spawn(tell_look(shell, updated.provider, updated.model))

    # -- MCP ------------------------------------------------------------

    async def mcp(self, name: str) -> None:
        shell = self.shell
        server = next((s for s in load_servers() if s.get("name") == name), None)
        if server is None:
            await self._add_server()
            return
        choice = await self._menu(
            say("MCP server {name}", name=name),
            [("edit", say("edit")), ("test", say("test it"))]
            + [("delete", say("delete"))],
        )
        if choice == "edit":
            await self._server_form(server)
        elif choice == "test":
            shell.spawn(self._try_servers([name]))
        elif choice == "delete":
            question = say("Delete MCP server {name}?", name=name)
            if await shell.panel(Confirm(question=question)):
                delete_server(name)
                shell.app.notify(say("MCP server {name} deleted", name=name), "success")

    async def _add_server(self) -> None:
        choice = await self._menu(
            say("Add MCP server"),
            [
                ("paste", say("paste what its README gives")),
                ("form", say("fill in its fields")),
            ],
        )
        if choice == "form":
            await self._server_form(None)
        elif choice == "paste":
            if servers := await self.pasted_servers():
                await self._keep_servers(servers)

    async def pasted_servers(self) -> list[dict[str, Any]]:
        """The servers of a text that is pasted, with what it leaves open filled in;
        none when that is broken off."""
        shell, text = self.shell, ""
        question = say(
            "Paste the JSON for Claude or Cursor, the command, or the address of the server"
        )
        while True:
            answer = await shell.panel(
                Prompt(question=question, value=text or None, multiline=True)
            )
            if not (text := str(answer or "")).strip():
                return []
            try:
                offer = offered(text)
                break
            except MCPConfigError as e:
                shell.app.notify(str(e), "error")
        values: dict[str, str] | None = {}
        if offer.blanks:
            fields = [
                {
                    "name": str(at),
                    "label": f"{blank.server} · {_blank_name(blank)}",
                    "hint": blank.value,
                }
                for at, blank in enumerate(offer.blanks)
            ]
            values = await shell.forms.ask(say("Still to fill in"), fields)
            if values is None:
                return []
        return offer.filled([values[str(at)] for at in range(len(offer.blanks))])

    async def _server_form(self, server: dict[str, Any] | None) -> None:
        shown = fields_of(server or {})
        is_program: dict[str, Any] = {"when": lambda v: v["transport"] == "stdio"}
        is_address: dict[str, Any] = {"when": lambda v: v["transport"] != "stdio"}

        def field(name: str, label: str, hint: str = "", **more: Any) -> dict:
            value = shown[name]
            return {"name": name, "label": label, "value": value, "hint": hint, **more}

        values = await self.shell.forms.ask(
            say("Edit MCP server") if server else say("Add MCP server"),
            [
                field("name", say("Name")),
                field(
                    "transport", say("Transport"), control="select", options=TRANSPORTS
                ),
                field(
                    "command", say("Command"), say("the program to run"), **is_program
                ),
                field("args", say("Arguments"), **is_program),
                field("env", say("Variables"), "KEY=value KEY2=value", **is_program),
                field(
                    "cwd",
                    say("Folder"),
                    say("the working folder if empty"),
                    **is_program,
                ),
                field("url", "URL", **is_address),
                field("headers", say("Headers"), '"Name: value"', **is_address),
                field("connect_timeout", say("Timeout (s)")),
            ],
            _check_server,
        )
        if values:
            before = str((server or {}).get("name") or "")
            await self._keep_servers([server_from(values)], before)

    async def _keep_servers(
        self, servers: list[dict[str, Any]], instead_of: str = ""
    ) -> None:
        """Save them and tell how their first start goes."""
        save_all(servers, instead_of)
        names = [one["name"] for one in servers]
        said = say("MCP servers saved: {names}", names=", ".join(names))
        self.shell.app.notify(said, "success")
        self.shell.spawn(self._try_servers(names))

    async def _try_servers(self, names: list[str]) -> None:
        notify = self.shell.app.notify

        async def one(name: str) -> None:
            result = await try_server(name)
            if result["ok"]:
                count = result["tool_count"]
                notify(
                    many(
                        count,
                        "{name} works: {n} tool",
                        "{name} works: {n} tools",
                        name=name,
                    ),
                    "success",
                )
            else:
                notify(said_by_server(result["error"]), "error")

        notify(
            say(
                "Starting {names}. A first start may download it.",
                names=", ".join(names),
            )
        )
        await asyncio.gather(*map(one, names))
