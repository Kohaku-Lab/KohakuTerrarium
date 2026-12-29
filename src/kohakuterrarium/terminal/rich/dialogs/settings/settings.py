"""Settings overlay — interactive config editor rendered inside the live region.

Mirrors the ModelPicker pattern: the RichCLIApp holds a single instance,
``open()`` flips ``visible`` True, and the app routes the status area
through ``render(width)`` until the overlay is closed. Key events arrive
via ``handle_key(name)`` for named keys and ``handle_text(char)`` for
printable chars (plugged into prompt_toolkit's ``Keys.Any`` with a
filter that only fires while the overlay is capturing input).

Scope covers the four non-trivial config surfaces today:

    Keys       — API keys per built-in provider (masked list + edit).
    Providers  — built-in (read-only) + user-defined backends (CRUD).
    Models     — presets (user + built-in). Set default + delete user.
    MCP        — MCP servers (name/transport/command/url CRUD).

Advanced fields that don't fit a single-line text box — variation_groups
on presets, MCP ``args``/``env`` JSON — are still editable via
``kt config`` / direct YAML and are intentionally skipped here. Everything
else persists through the same functions the web frontend calls, so the
CLI overlay, ``kt config``, and the settings page stay in lock-step.
"""

from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.terminal.rich.dialogs.settings.drives import (
    DriveSettingsSection,
)
from kohakuterrarium.terminal.rich.dialogs.settings.model import TABS
from kohakuterrarium.terminal.rich.dialogs.settings.render import render_overlay
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    save_api_key,
)
from kohakuterrarium.llm.profiles.removal import presets_of
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.profiles.resolve import (
    default_stays,
    delete_profile,
    get_default_model,
)
from kohakuterrarium.llm.profiles.resolve import list_all as list_all_presets
from kohakuterrarium.llm.profiles.resolve import (
    load_backends,
    load_presets,
    save_backend,
    set_default_model,
)
from kohakuterrarium.mcp.transports import MCP_TRANSPORT_CHOICES
from kohakuterrarium.studio.identity.api_keys import get_existing_key
from kohakuterrarium.studio.identity.llm.backends import remove_backend
from kohakuterrarium.studio.identity.llm.uses import told
from kohakuterrarium.studio.identity.mcp.form import (
    fields_of,
    offered,
    save_all,
    server_from,
)
from kohakuterrarium.studio.identity.mcp.servers import load_servers, save_servers
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_BUILTIN_PROVIDERS = {
    "codex",
    "openai",
    "openrouter",
    "anthropic",
    "gemini",
    "mimo",
    "kimi-code",
    "glm-coding",
}
_BACKEND_TYPES = ["openai", "codex"]
_TRANSPORTS = list(MCP_TRANSPORT_CHOICES)


@dataclass
class FormField:
    """Single editable row inside a form."""

    label: str
    key: str
    value: str = ""
    options: list[str] | None = None
    secret: bool = False
    hint: str = ""


@dataclass
class FormState:
    title: str
    action: str  # set_key, add_provider, edit_provider, add_mcp, or edit_mcp
    fields: list[FormField]
    cursor: int = 0
    message: str = ""
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConfirmState:
    message: str
    action: str
    context: dict[str, Any] = field(default_factory=dict)
    # The label of a second yes (key ``p``) that takes more along.
    also: str = ""


class SettingsOverlay:
    """Tabbed settings editor with list/form/confirm modes."""

    def __init__(self, get_engine: Any = None) -> None:
        self.visible = False
        self.mode = "list"  # list, form, or confirm
        self.tab = TABS[0]
        self._cursor: dict[str, int] = {t: 0 for t in TABS}
        self._entries: dict[str, list[dict[str, Any]]] = {t: [] for t in TABS}
        self._form: FormState | None = None
        self._confirm: ConfirmState | None = None
        self._flash: str = ""
        self.drive_section = DriveSettingsSection(get_engine=get_engine)

    def open(self) -> None:
        self.mode = "list"
        self.tab = TABS[0]
        self._form = None
        self._confirm = None
        self._flash = ""
        self._refresh_all()
        self.visible = True

    def close(self) -> None:
        self.visible = False
        self.mode = "list"
        self._form = None
        self._confirm = None

    def is_capturing_text(self) -> bool:
        """True when printable characters should flow into a form field."""
        return self.visible and self.mode == "form" and self._form is not None

    def _refresh_all(self) -> None:
        for tab in TABS:
            self._refresh_tab(tab)

    def _refresh_tab(self, tab: str) -> None:
        try:
            if tab == "API keys":
                self._entries[tab] = self._load_keys()
            elif tab == "Providers":
                self._entries[tab] = self._load_providers()
            elif tab == "Models":
                self._entries[tab] = self._load_models()
            elif tab == "MCP":
                self._entries[tab] = self._load_mcp()
            elif tab == "Drives":
                self.drive_section.reload()
        except Exception as e:
            logger.warning("settings: refresh failed", tab=tab, error=str(e))
            self._entries[tab] = []
        total = len(self._entries[tab])
        if total == 0:
            self._cursor[tab] = 0
        else:
            self._cursor[tab] = min(self._cursor.get(tab, 0), total - 1)

    def _load_keys(self) -> list[dict[str, Any]]:
        backends = load_backends()
        rows: list[dict[str, Any]] = []
        for name, backend in sorted(backends.items()):
            if backend.backend_type == "codex":
                # OAuth credentials are managed by the login flow, not this form.
                rows.append(
                    {
                        "provider": name,
                        "masked": say("sign in with {command}", command="/login codex"),
                        "has_key": False,
                        "env": "",
                        "readonly": True,
                    }
                )
                continue
            key = get_existing_key(name)
            masked = _mask_key(key) if key else ""
            rows.append(
                {
                    "provider": name,
                    "masked": masked or say("none"),
                    "has_key": bool(key),
                    "env": backend.api_key_env or PROVIDER_KEY_MAP.get(name, ""),
                    "readonly": False,
                }
            )
        for name in sorted(set(PROVIDER_KEY_MAP) - set(backends)):
            key = get_existing_key(name)
            rows.append(
                {
                    "provider": name,
                    "masked": _mask_key(key) if key else say("none"),
                    "has_key": bool(key),
                    "env": PROVIDER_KEY_MAP[name],
                    "readonly": False,
                }
            )
        return rows

    def _load_providers(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for name, backend in sorted(load_backends().items()):
            rows.append(
                {
                    "name": name,
                    "backend_type": backend.backend_type,
                    "base_url": backend.base_url or "",
                    "api_key_env": backend.api_key_env or "",
                    "built_in": name in _BUILTIN_PROVIDERS,
                }
            )
        rows.append({"name": say("+ add a provider"), "is_add_row": True})
        return rows

    def _load_models(self) -> list[dict[str, Any]]:
        entries = list_all_presets()
        user_keys = set(load_presets().keys())
        default = get_default_model()
        # Legacy defaults may omit the provider prefix.
        default_provider, default_bare = (
            default.split("/", 1) if "/" in default else ("", default)
        )
        rows: list[dict[str, Any]] = []
        for e in entries:
            provider = e.get("provider") or ""
            name = e["name"]
            is_default = False
            if default:
                if default_provider:
                    is_default = provider == default_provider and name == default_bare
                else:
                    is_default = name == default or e["model"] == default
            rows.append(
                {
                    "name": name,
                    "model": e["model"],
                    "provider": provider,
                    "available": e.get("available", True),
                    "provider_missing": e.get("provider_missing", False),
                    "is_default": is_default,
                    "user_defined": (provider, name) in user_keys,
                }
            )
        return rows

    def _load_mcp(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for s in load_servers():
            shown = {"name": "", "transport": "stdio", "command": "", "url": ""}
            rows.append({**shown, "connect_timeout": None, **s})
        rows.append({"name": say("+ add an MCP server"), "is_add_row": True})
        return rows

    def handle_key(self, key: str) -> bool:
        """Route named keys (up/down/enter/escape/tab/backspace/…)."""
        if not self.visible:
            return False
        if self.tab == "Drives" and self.mode == "list":
            return self._drives_key(key)
        if self.mode == "confirm":
            return self._confirm_key(key)
        if self.mode == "form":
            return self._form_key(key)
        return self._list_key(key)

    def _drives_key(self, key: str) -> bool:
        """Named-key routing for the Drives tab (tab switch + section)."""
        section = self.drive_section
        if not section.editing:
            if key == "escape":
                self.close()
                return True
            if key == "tab":
                self._cycle_tab(1)
                return True
            if key in ("s-tab", "backtab"):
                self._cycle_tab(-1)
                return True
        return section.handle_key(key)

    def handle_text(self, char: str) -> bool:
        """Route a printable char (single-character ``event.data``)."""
        if not self.visible or not char:
            return False
        if self.tab == "Drives" and self.mode == "list":
            return self.drive_section.handle_text(char)
        if self.mode == "confirm":
            if char in ("y", "Y"):
                self._confirm_apply(True)
                return True
            if char in ("p", "P") and self._confirm and self._confirm.also:
                self._confirm.context["also"] = True
                self._confirm_apply(True)
                return True
            if char in ("n", "N"):
                self._confirm_apply(False)
                return True
            return True  # Confirm mode owns all printable input.
        if self.tab == "MCP" and self._pastes_server(char):
            self._paste_server(char)
            return True
        if self.mode == "form":
            field_ = self._form_current_field()
            if field_ is None:
                return True
            # Typing selects the first matching enum option.
            if field_.options:
                for opt in field_.options:
                    if opt.lower().startswith(char.lower()):
                        field_.value = opt
                        return True
                return True
            field_.value += char
            return True
        return self._list_letter(char)

    def _list_key(self, key: str) -> bool:
        if key in ("escape",):
            self.close()
            return True
        if key in ("up", "c-p"):
            self._move(-1)
            return True
        if key in ("down", "c-n"):
            self._move(1)
            return True
        if key in ("pageup",):
            self._move(-5)
            return True
        if key in ("pagedown",):
            self._move(5)
            return True
        if key in ("tab",):
            self._cycle_tab(1)
            return True
        if key in ("s-tab", "backtab"):
            self._cycle_tab(-1)
            return True
        if key in ("enter",):
            self._list_activate()
            return True
        return False

    def _list_letter(self, char: str) -> bool:
        if char == "d":
            self._list_delete()
            return True
        # Modal input must not leak into the composer behind the overlay.
        return True

    def _current_row(self) -> dict[str, Any] | None:
        rows = self._entries.get(self.tab) or []
        if not rows:
            return None
        idx = max(0, min(self._cursor[self.tab], len(rows) - 1))
        return rows[idx]

    def _move(self, delta: int) -> None:
        rows = self._entries.get(self.tab) or []
        if not rows:
            return
        self._cursor[self.tab] = max(
            0, min(len(rows) - 1, self._cursor[self.tab] + delta)
        )
        self._flash = ""

    def _cycle_tab(self, delta: int) -> None:
        idx = TABS.index(self.tab)
        idx = (idx + delta) % len(TABS)
        self.tab = TABS[idx]
        self._flash = ""
        if self.tab == "Drives" and not self.drive_section.editing:
            self.drive_section.reload()

    def _list_activate(self) -> None:
        row = self._current_row()
        if row is None:
            return
        if self.tab == "API keys":
            if row.get("readonly"):
                self._flash = say(
                    "{provider}: sign in with {command}",
                    provider=row["provider"],
                    command="/login codex",
                )
                return
            self._form = FormState(
                title=say("API key for {provider}", provider=row["provider"]),
                action="set_key",
                fields=[
                    FormField(
                        label="API key",
                        key="key",
                        value="",
                        secret=True,
                        hint=(
                            say("without one: the variable {name}", name=row["env"])
                            if row["env"]
                            else ""
                        ),
                    ),
                ],
                context={"provider": row["provider"]},
            )
            self.mode = "form"
            return
        if self.tab == "Providers":
            if row.get("is_add_row"):
                self._form = self._build_provider_form(None)
                self.mode = "form"
                return
            if row.get("built_in"):
                self._flash = say(
                    "{name} is built in and stays as it is.", name=row["name"]
                )
                return
            self._form = self._build_provider_form(row)
            self.mode = "form"
            return
        if self.tab == "Models":
            if row.get("provider_missing"):
                self._flash = say("{name}: its provider is gone", name=row["name"])
                return
            if not row.get("available"):
                self._flash = say(
                    "{name}: its provider has no key yet", name=row["name"]
                )
                return
            # Bare names are ambiguous across providers — persist the row's own.
            provider = row.get("provider") or ""
            identifier = f"{provider}/{row['name']}" if provider else row["name"]
            try:
                set_default_model(identifier)
                self._flash = say("default model: {model}", model=identifier)
                self._refresh_tab("Models")
            except Exception as e:
                self._flash = say("Error: {error}", error=reason_of(e))
            return
        if self.tab == "MCP":
            if row.get("is_add_row"):
                self._form = self._build_mcp_form(None)
                self.mode = "form"
                return
            self._form = self._build_mcp_form(row)
            self.mode = "form"
            return

    def _list_delete(self) -> None:
        row = self._current_row()
        if row is None or row.get("is_add_row"):
            return
        if self.tab == "API keys":
            if row.get("readonly") or not row.get("has_key"):
                return
            self._confirm = ConfirmState(
                message=say(
                    "Remove the API key for {provider}?", provider=row["provider"]
                ),
                action="delete_key",
                context={"provider": row["provider"]},
            )
            self.mode = "confirm"
            return
        if self.tab == "Providers":
            if row.get("built_in"):
                self._flash = say(
                    "{name} is built in and stays as it is.", name=row["name"]
                )
                return
            own = presets_of(row["name"])
            asked = "Delete provider {name}? Its models: {models}"
            self._confirm = ConfirmState(
                message=(
                    say(asked, name=row["name"], models=", ".join(own))
                    if own
                    else say("Delete provider {name}?", name=row["name"])
                ),
                action="delete_provider",
                context={"name": row["name"]},
                also=say("Yes, and its models too") if own else "",
            )
            self.mode = "confirm"
            return
        if self.tab == "Models":
            if not row.get("user_defined"):
                self._flash = say(
                    "{name} is built in and stays as it is.", name=row["name"]
                )
                return
            identifier = f"{row.get('provider', '')}/{row['name']}".lstrip("/")
            self._confirm = ConfirmState(
                message=say("Delete model {key}?", key=identifier),
                action="delete_preset",
                context={"name": row["name"], "provider": row.get("provider", "")},
            )
            self.mode = "confirm"
            return
        if self.tab == "MCP":
            self._confirm = ConfirmState(
                message=say("Delete MCP server {name}?", name=row["name"]),
                action="delete_mcp",
                context={"name": row["name"]},
            )
            self.mode = "confirm"
            return

    def _build_provider_form(self, row: dict[str, Any] | None) -> FormState:
        editing = row is not None
        return FormState(
            title=say("Edit provider" if editing else "Add provider"),
            action=("edit_provider" if editing else "add_provider"),
            fields=[
                FormField(
                    label="Name",
                    key="name",
                    value=(row["name"] if row else ""),
                    hint="one word, used by no other",
                ),
                FormField(
                    label="Protocol",
                    key="backend_type",
                    value=(row["backend_type"] if row else "openai"),
                    options=list(_BACKEND_TYPES),
                    hint="←/→ choose",
                ),
                FormField(
                    label="Address",
                    key="base_url",
                    value=(row.get("base_url", "") if row else ""),
                    hint="https://api.example.com/v1",
                ),
                FormField(
                    label="API key variable",
                    key="api_key_env",
                    value=(row.get("api_key_env", "") if row else ""),
                    hint="optional, e.g. MY_API_KEY",
                ),
            ],
            context={"original_name": row["name"] if row else ""},
        )

    def _build_mcp_form(
        self, row: dict[str, Any] | None, new: bool = False
    ) -> FormState:
        editing = row is not None and not new
        values = fields_of(row or {})

        def text(label: str, key: str, hint: str) -> FormField:
            return FormField(label=label, key=key, value=values[key], hint=hint)

        return FormState(
            title=say(
                "Edit MCP server"
                if editing
                else "Add MCP server: paste what its README gives, or fill in"
            ),
            action=("edit_mcp" if editing else "add_mcp"),
            fields=[
                text("Name", "name", "one word, used by no other"),
                FormField(
                    label="Way",
                    key="transport",
                    value=values["transport"],
                    options=list(_TRANSPORTS),
                    hint="←/→ choose",
                ),
                text("Command", "command", "stdio: the program"),
                text("Arguments", "args", "stdio: its arguments"),
                text("Variables", "env", "stdio: KEY=value KEY2=value"),
                text("Folder", "cwd", "stdio: where it runs (optional)"),
                text("Address", "url", "streamable_http / sse: https://…"),
                text("Headers", "headers", 'streamable_http / sse: "Name: value"'),
                text("Longest wait", "connect_timeout", "seconds, optional"),
            ],
            context={"original_name": row["name"] if editing else ""},
        )

    def _pastes_server(self, text: str) -> bool:
        """Whether ``text`` is meant to be a whole server and not one field of it."""
        if self.mode == "list":
            return len(text) > 1
        if self._form is None or self._form.action != "add_mcp":
            return False
        field_ = self._form_current_field()
        in_name = field_ is not None and field_.key == "name"
        return "{" in text or (in_name and (" " in text or "://" in text))

    def _paste_server(self, text: str) -> None:
        """Take what the README of an MCP server gives: one fills the form."""
        try:
            offer = offered(text)
        except MCPConfigError as e:
            self._flash = reason_of(e)
            if self._form is not None:
                self._form.message = reason_of(e)
            return
        if len(offer.servers) > 1:
            save_all(offer.servers)
            self._form, self.mode = None, "list"
            names = ", ".join(one["name"] for one in offer.servers)
            self._flash = say("MCP servers saved: {names}", names=names)
            self._refresh_tab("MCP")
        else:
            [server] = offer.servers
            self._form = self._build_mcp_form(server, new=True)
            self.mode = "form"
        if offer.blanks:
            left = ", ".join(dict.fromkeys(one.value for one in offer.blanks))
            said = say("Still to fill in: {names}", names=left)
            if self._form is None:
                self._flash = f"{self._flash}. {said}"
            else:
                self._form.message = said

    def _form_current_field(self) -> FormField | None:
        if self._form is None or not self._form.fields:
            return None
        return self._form.fields[self._form.cursor]

    def _form_key(self, key: str) -> bool:
        if self._form is None:
            return False
        if key == "escape":
            self._form = None
            self.mode = "list"
            return True
        if key in ("tab", "down"):
            self._form.cursor = (self._form.cursor + 1) % len(self._form.fields)
            return True
        if key in ("s-tab", "backtab", "up"):
            self._form.cursor = (self._form.cursor - 1) % len(self._form.fields)
            return True
        if key == "left":
            field_ = self._form_current_field()
            if field_ and field_.options:
                self._cycle_field_option(field_, -1)
            return True
        if key == "right":
            field_ = self._form_current_field()
            if field_ and field_.options:
                self._cycle_field_option(field_, +1)
            return True
        if key in ("backspace", "c-h"):
            field_ = self._form_current_field()
            if field_ and not field_.options and field_.value:
                field_.value = field_.value[:-1]
            return True
        if key == "enter":
            if self._form.cursor < len(self._form.fields) - 1:
                self._form.cursor += 1
                return True
            self._form_submit()
            return True
        return True  # The modal form owns all named keys.

    def _cycle_field_option(self, field_: FormField, delta: int) -> None:
        opts = field_.options or []
        if not opts:
            return
        if field_.value in opts:
            i = opts.index(field_.value)
        else:
            i = 0
        field_.value = opts[(i + delta) % len(opts)]

    def _form_submit(self) -> None:
        if self._form is None:
            return
        values = {f.key: f.value.strip() for f in self._form.fields}
        action = self._form.action
        ctx = self._form.context
        try:
            if action == "set_key":
                provider = ctx["provider"]
                if not values.get("key"):
                    self._form.message = say("The key is missing.")
                    return
                with default_stays():
                    save_api_key(provider, values["key"])
                self._flash = say("{provider}: key saved", provider=provider)
                self._refresh_tab("API keys")
            elif action in ("add_provider", "edit_provider"):
                name = values.get("name", "")
                if not name:
                    self._form.message = say("The name is missing.")
                    return
                if action == "add_provider" and name in load_backends():
                    self._form.message = say(
                        "A provider {name} is there already.", name=name
                    )
                    return
                # Renaming would orphan presets pinned to the original provider.
                if (
                    action == "edit_provider"
                    and ctx.get("original_name")
                    and name != ctx["original_name"]
                ):
                    self._form.message = say(
                        "The name stays: delete the provider and add a new one."
                    )
                    return
                kind = values.get("backend_type", "openai")
                saved = load_backends().get(name) or LLMBackend(name, kind)
                backend = saved.edited(
                    kind, values.get("base_url", ""), values.get("api_key_env", "")
                )
                save_backend(backend, preserve_api_dialect=True)
                self._flash = say("provider {new} saved", new=name)
                self._refresh_tab("Providers")
                self._refresh_tab("API keys")
            elif action in ("add_mcp", "edit_mcp"):
                name = values.get("name", "")
                if not name:
                    self._form.message = say("The name is missing.")
                    return
                save_all([server_from(values)], ctx.get("original_name", ""))
                self._flash = say("MCP server {name} saved", name=name)
                self._refresh_tab("MCP")
        except Exception as e:
            self._form.message = say("Error: {error}", error=reason_of(e))
            return
        self._form = None
        self.mode = "list"

    def _confirm_key(self, key: str) -> bool:
        if key == "escape":
            self._confirm = None
            self.mode = "list"
            return True
        if key == "enter":
            self._confirm_apply(True)
            return True
        return True  # The modal confirmation owns all named keys.

    def _confirm_apply(self, yes: bool) -> None:
        state = self._confirm
        self._confirm = None
        self.mode = "list"
        if not yes or state is None:
            return
        try:
            if state.action == "delete_key":
                save_api_key(state.context["provider"], "")
                self._flash = say(
                    "{provider}: key removed", provider=state.context["provider"]
                )
                self._refresh_tab("API keys")
            elif state.action == "delete_provider":
                name = state.context["name"]
                deleted = remove_backend(name, state.context.get("also", False))
                if deleted is None:
                    self._flash = say("unknown provider: {name}", name=name)
                    return
                self._flash = " ".join(
                    [say("provider {name} deleted.", name=name), *told(deleted)]
                )
                for tab in ("Providers", "API keys", "Models"):
                    self._refresh_tab(tab)
            elif state.action == "delete_preset":
                delete_profile(state.context["name"], state.context.get("provider", ""))
                identifier = (
                    f"{state.context.get('provider', '')}/{state.context['name']}"
                ).lstrip("/")
                self._flash = say("model {key} deleted", key=identifier)
                self._refresh_tab("Models")
            elif state.action == "delete_mcp":
                servers = load_servers()
                servers = [s for s in servers if s.get("name") != state.context["name"]]
                save_servers(servers)
                self._flash = say(
                    "MCP server {name} deleted", name=state.context["name"]
                )
                self._refresh_tab("MCP")
        except Exception as e:
            self._flash = say("Error: {error}", error=reason_of(e))

    def render(self, width: int) -> str:
        return render_overlay(self, width)


def _mask_key(key: str) -> str:
    if len(key) <= 8:
        return "••••"
    return f"{key[:4]}…{key[-4:]}"
