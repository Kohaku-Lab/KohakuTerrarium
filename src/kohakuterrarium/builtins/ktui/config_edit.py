"""Creating and editing configuration from ``/config`` and the Settings page, through the
same functions as ``kt config``, kt-cli's settings and the web settings page:

* **Providers**: add (name, backend type, base URL, key variable), edit, delete (built-in
  ones are read only); signing in is ``sign_in.py``.
* **Models**: add or edit a preset (name, provider, model id, context and output sizes,
  temperature, reasoning effort), delete one of yours, make one the default.
* **MCP servers**: add, edit, delete.
* **Goals**: create a goal drive for the focused creature.

Each entry opens a menu of its actions, then a form (``forms.py``).
"""

import asyncio
from typing import TYPE_CHECKING

from kohakutui.ui import Confirm, Picker

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.models.offers import model_label
from kohakuterrarium.llm.discovery import discover_models, supports_discovery
from kohakuterrarium.llm.profiles.backends import is_builtin_backend
from kohakuterrarium.llm.profiles.removal import presets_of
from kohakuterrarium.llm.profiles.resolve import (
    delete_profile,
    load_backends,
    load_presets,
    save_backend,
    save_profile,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.mcp.transports import MCP_TRANSPORT_CHOICES, choice_for_transport
from kohakuterrarium.studio.identity.api_keys import get_existing_key
from kohakuterrarium.studio.identity.llm.backends import remove_backend
from kohakuterrarium.studio.identity.llm.default import resolve_and_set_default
from kohakuterrarium.studio.identity.llm.profiles import save_discovered_model
from kohakuterrarium.studio.identity.llm.uses import told
from kohakuterrarium.studio.identity.mcp.servers import load_servers, save_servers
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

BACKEND_TYPES = ["openai", "codex", "anthropic", "gemini"]
TRANSPORTS = list(MCP_TRANSPORT_CHOICES)
EFFORTS = ["", "minimal", "low", "medium", "high", "xhigh"]


def provider_rows() -> list[dict]:
    rows = []
    for name, b in sorted(load_backends().items()):
        built_in = is_builtin_backend(b)
        rows.append(
            {
                "label": name,
                "detail": " · ".join(
                    p
                    for p in (
                        b.backend_type,
                        b.base_url or "",
                        "built in" if built_in else "",
                    )
                    if p
                ),
                "value": f"cfg:provider:{name}",
            }
        )
    rows.append({"label": "+ add a provider", "value": "cfg:provider:", "tone": "info"})
    return rows


def model_rows() -> list[dict]:
    providers = load_backends()
    rows = [
        {
            "label": f"{provider}/{name}" if provider else name,
            "detail": one_line(preset.model, 40)
            + ("" if provider in providers else " · its provider is gone"),
            "value": f"cfg:model:{provider}/{name}",
        }
        for (provider, name), preset in sorted(load_presets().items())
    ]
    rows.append(
        {"label": "Browse provider models", "value": "cfg:catalog:", "tone": "info"}
    )
    rows.append({"label": "+ add a model", "value": "cfg:model:", "tone": "info"})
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
    rows.append({"label": "+ add an MCP server", "value": "cfg:mcp:", "tone": "info"})
    return rows


def _number(text: str) -> float | None:
    """An optional number; raises ``ValueError`` for what is none."""
    return float(text) if text.strip() else None


async def _check_model(values: dict[str, str]) -> dict[str, str]:
    """Why the answers of the model form are not taken, by field."""
    wrong = {k: "is needed" for k in ("name", "model") if not values[k].strip()}
    for size in ("max_context", "max_output"):
        if not values[size].strip().isdecimal():
            wrong[size] = "takes a whole number"
    return wrong | _check_number(values, "temperature", "takes a number")


async def _check_server(values: dict[str, str]) -> dict[str, str]:
    wrong = {} if values["name"].strip() else {"name": "is needed"}
    return wrong | _check_number(values, "connect_timeout", "takes seconds")


def _check_number(values: dict[str, str], name: str, why: str) -> dict[str, str]:
    try:
        _number(values[name])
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
            self.shell.app.notify(f"{kind}: {one_line(str(exc), 90)}", "error")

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
            actions = [("login", "sign in / set the key")]
            if not built_in:
                actions += [("edit", "edit"), ("delete", "delete")]
            choice = await self._menu(f"Provider {name}", actions)
            if choice == "login":
                await shell.sign_in.provider(name)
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
                why = "needs a name without spaces"
            elif backend is None and new in load_backends():
                why = "is taken by another provider"
            elif backend is not None and new != name:
                why = "stays as it is: delete the provider and add a new one"
            return {"name": why} if why else {}

        values = await shell.forms.ask(
            "Edit provider" if backend else "Add provider",
            [
                {
                    "name": "name",
                    "label": "Name",
                    "value": name,
                    "hint": "unique id, no spaces",
                },
                {
                    "name": "backend_type",
                    "label": "Backend type",
                    "control": "select",
                    "options": BACKEND_TYPES,
                    "value": backend.backend_type if backend else "openai",
                },
                {
                    "name": "base_url",
                    "label": "Base URL",
                    "value": backend.base_url if backend else "",
                    "hint": "https://api.example.com/v1",
                },
                {
                    "name": "api_key_env",
                    "label": "API key variable",
                    "value": backend.api_key_env if backend else "",
                    "hint": "optional, e.g. MY_API_KEY",
                },
            ],
            check,
        )
        if not values:
            return None
        new = values["name"].strip()
        save_backend(
            LLMBackend(
                name=new,
                backend_type=values["backend_type"],
                base_url=values["base_url"].strip(),
                api_key_env=values["api_key_env"].strip(),
            ),
            preserve_api_dialect=True,
        )
        shell.app.notify(f"provider {new} saved", "success")
        if backend is None and not get_existing_key(new):
            await shell.sign_in.key(new)
        return new

    async def _delete_provider(self, name: str) -> None:
        """Ask, with its presets by name and as a choice when it has any."""
        shell = self.shell
        own = await asyncio.to_thread(presets_of, name)
        if own:
            too = "its preset" if len(own) == 1 else f"its {len(own)} presets"
            choice = await self._menu(
                f"Delete provider {name}? Its presets: {', '.join(own)}",
                [
                    ("provider", "delete the provider, keep the presets"),
                    ("presets", f"delete the provider and {too} too"),
                    ("no", "cancel"),
                ],
            )
            if choice not in ("provider", "presets"):
                return
        else:
            choice = "provider"
            if not await shell.panel(Confirm(question=f"Delete provider {name}?")):
                return
        deleted = await asyncio.to_thread(remove_backend, name, choice == "presets")
        if deleted is None:
            shell.app.notify(f"provider {name} is not there any more", "error")
            return
        shell.app.notify(
            " ".join([f"provider {name} deleted.", *told(deleted)]),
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
        provider = await self._menu("Browse provider models · choose provider", choices)
        if not provider:
            return
        models = await discover_models(provider)
        if not models:
            shell.app.notify(f"{provider} returned no models", "info")
            return
        by_id = {model.id: model for model in models}
        items = [
            {
                "label": model_label(m.name, m.id),
                "value": m.id,
            }
            for m in models
        ]
        selected = await shell.panel(
            Picker(
                items=items,
                title=f"Models · {provider}",
                placeholder="Filter by name or ID",
            )
        )
        if selected not in by_id:
            return
        if await shell.panel(
            Confirm(question=f"Save preset for {provider}/{selected}?")
        ):
            preset, created = await asyncio.to_thread(
                save_discovered_model, provider, by_id[selected]
            )
            shell.app.notify(
                f"{'Saved' if created else 'Existing preset:'} {provider}/{preset.name}",
                "success",
            )

    async def model(self, key: str) -> None:
        shell = self.shell
        provider, _, name = key.partition("/")
        preset = load_presets().get((provider, name)) if key else None
        if preset is not None:
            choice = await self._menu(
                f"Model {key}",
                [
                    ("default", "make it the default"),
                    ("edit", "edit"),
                    ("delete", "delete"),
                ],
            )
            if choice == "default":
                identifier, error = resolve_and_set_default(key)
                shell.app.notify(
                    error or f"default model: {identifier}",
                    "error" if error else "success",
                )
                return
            if choice == "delete":
                if await shell.panel(Confirm(question=f"Delete model {key}?")):
                    delete_profile(name, provider)
                    shell.app.notify(f"model {key} deleted", "success")
                return
            if choice != "edit":
                return
        backends = load_backends()
        values = await shell.forms.ask(
            "Edit model" if preset else "Add model",
            [
                {"name": "name", "label": "Name", "value": name, "hint": "e.g. my-gpt"},
                {
                    "name": "provider",
                    "label": "Provider",
                    "control": "select",
                    "options": sorted(backends),
                    "value": provider or min(backends, default=""),
                },
                {
                    "name": "model",
                    "label": "Model id",
                    "value": preset.model if preset else "",
                    "hint": "what the provider calls it",
                },
                {
                    "name": "max_context",
                    "label": "Context window",
                    "value": str(preset.max_context if preset else 256000),
                },
                {
                    "name": "max_output",
                    "label": "Max output",
                    "value": str(preset.max_output if preset else 65536),
                },
                {
                    "name": "temperature",
                    "label": "Temperature",
                    "value": (
                        ""
                        if not preset or preset.temperature is None
                        else str(preset.temperature)
                    ),
                    "hint": "empty: the provider's",
                },
                {
                    "name": "reasoning_effort",
                    "label": "Reasoning effort",
                    "control": "select",
                    "options": EFFORTS,
                    "value": preset.reasoning_effort if preset else "",
                },
            ],
            _check_model,
        )
        if not values:
            return
        updated = LLMPreset(
            name=values["name"].strip(),
            model=values["model"].strip(),
            provider=values["provider"],
            max_context=int(values["max_context"]),
            max_output=int(values["max_output"]),
            temperature=_number(values["temperature"]),
            reasoning_effort=values["reasoning_effort"],
        )
        if preset is not None:
            # what the form does not show is kept
            updated.service_tier = preset.service_tier
            updated.extra_body = preset.extra_body
            updated.retry_policy = preset.retry_policy
            updated.provider_native_tools = preset.provider_native_tools
            updated.variation_groups = preset.variation_groups
            updated.context_window = preset.context_window
            updated.inherit_context_fold(preset)
        save_as = preset is not None and (updated.provider, updated.name) != (
            provider,
            name,
        )
        if save_as and backends[updated.provider].backend_type == "openai":
            updated.api_dialect = preset.api_dialect
        save_profile(updated, preserve_api_dialect=not save_as)
        shell.app.notify(f"model {updated.provider}/{updated.name} saved", "success")

    # -- MCP ------------------------------------------------------------

    async def mcp(self, name: str) -> None:
        shell = self.shell
        servers = load_servers()
        server = (
            next((s for s in servers if s.get("name") == name), None) if name else None
        )
        if server is not None:
            choice = await self._menu(
                f"MCP server {name}", [("edit", "edit"), ("delete", "delete")]
            )
            if choice == "delete":
                if await shell.panel(Confirm(question=f"Delete MCP server {name}?")):
                    save_servers([s for s in servers if s.get("name") != name])
                    shell.app.notify(f"MCP server {name} deleted", "success")
                return
            if choice != "edit":
                return
        server = server or {}
        values = await shell.forms.ask(
            "Edit MCP server" if name else "Add MCP server",
            [
                {"name": "name", "label": "Name", "value": name},
                {
                    "name": "transport",
                    "label": "Transport",
                    "control": "select",
                    "options": TRANSPORTS,
                    "value": choice_for_transport(server.get("transport")),
                },
                {
                    "name": "command",
                    "label": "Command",
                    "value": server.get("command", ""),
                    "hint": "stdio: the program to run",
                },
                {
                    "name": "url",
                    "label": "URL",
                    "value": server.get("url", ""),
                    "hint": "streamable_http / sse: the endpoint",
                },
                {
                    "name": "connect_timeout",
                    "label": "Timeout (s)",
                    "value": str(server.get("connect_timeout") or ""),
                },
            ],
            _check_server,
        )
        if not values:
            return
        new = values["name"].strip()
        kept = [s for s in servers if s.get("name") not in {new, name}]
        kept.append(
            {
                "name": new,
                "transport": values["transport"],
                "command": values["command"].strip(),
                "url": values["url"].strip(),
                "connect_timeout": _number(values["connect_timeout"]),
                "args": server.get("args", []),
                "env": server.get("env", {}),
                "headers": server.get("headers", {}),
            }
        )
        save_servers(kept)
        shell.app.notify(f"MCP server {new} saved · new sessions use it", "success")
