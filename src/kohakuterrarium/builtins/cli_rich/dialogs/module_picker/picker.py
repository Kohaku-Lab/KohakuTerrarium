"""Module picker overlay for runtime-configurable modules.

Pattern mirrors :class:`SettingsOverlay`:

* Tabs across the top (one per module type).
* List mode with a row-per-module cursor; ``t`` turns the plugin or
  tool on the row on / off; ``Enter`` opens the edit form.
* Form mode with schema-driven fields. ``Tab`` / ``↑↓`` cycles
  fields, ``←→`` cycles enum options, printable chars edit string
  / numeric fields, ``Enter`` submits.
* No confirm sub-mode — option edits just save; toggle is reversible.

Pushed by:

* The ``/module`` (no-args) slash-command intercept in
  :class:`RichCLIApp._handle_slash` (analogous to ``/model``).
* The ``/module edit <name>`` intercept which opens straight into
  the form for the named module, skipping ``$EDITOR``.

Lives inside the live region the same way ``ModelPicker`` and
``SettingsOverlay`` do; the app routes ``_status_text`` through
``self.module_picker.render(width)`` while ``visible`` is True.
"""

import asyncio
import json
from typing import Any, Callable

from kohakuterrarium.builtins.cli_rich.dialogs.module_picker.model import (
    DEFAULT_TAB_ORDER,
    ModuleEntry,
    ModuleFormField,
    ModuleFormState,
    module_key,
)
from kohakuterrarium.builtins.cli_rich.dialogs.module_picker.render import (
    render_overlay,
)
from kohakuterrarium.builtins.command_words.origins import said_origin
from kohakuterrarium.builtins.ktui.words import reason_of, say
from kohakuterrarium.builtins.module_words import ModuleWords, editor_kind
from kohakuterrarium.core.agent.tools.enablement import switch_tool, tool_switch_state
from kohakuterrarium.core.agent.tools.options import agent_tool_inventory
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.core.tools.switch import subagent_inventory, switch_subagent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ModulePicker:
    """Browse, toggle, and edit configurable agent modules."""

    def __init__(self, get_agent: Callable[[], Any]) -> None:
        self._get_agent = get_agent
        self.visible: bool = False
        self.mode: str = "list"  # list or form
        self.active_type: str = "plugin"
        self._entries_by_type: dict[str, list[ModuleEntry]] = {}
        self._cursor: dict[str, int] = {}
        self._form: ModuleFormState | None = None
        self._flash: str = ""
        # Keeps the task that loads a plugin just turned on.
        self._loading: asyncio.Future | None = None

    def open(self, *, edit_target: str = "") -> None:
        """Open the list or directly edit a resolvable module target."""
        self.mode = "list"
        self._form = None
        self._flash = ""
        self._reload()
        if edit_target.strip():
            entry = self._resolve(edit_target.strip())
            if entry is not None:
                self.active_type = entry.type
                self._open_form_for(entry)
        self.visible = True

    def close(self) -> None:
        self.visible = False
        self.mode = "list"
        self._form = None

    def is_capturing_text(self) -> bool:
        """Return whether a form currently owns printable input."""
        return self.visible and self.mode == "form" and self._form is not None

    def _reload(self) -> None:
        agent = self._get_agent()
        if agent is None:
            self._entries_by_type = {}
            return
        plugins: list[ModuleEntry] = []
        natives: list[ModuleEntry] = []
        tools: list[ModuleEntry] = []
        mgr = getattr(agent, "plugins", None)
        if mgr:
            for entry in mgr.list_plugins_with_options():
                plugins.append(
                    ModuleEntry(
                        type="plugin",
                        name=entry["name"],
                        description=ModuleWords(
                            {**entry, "type": "plugin"}, system_language()
                        ).about,
                        schema=entry.get("schema", {}) or {},
                        options=entry.get("options", {}) or {},
                        enabled=entry.get("enabled", True),
                        priority=entry.get("priority"),
                    )
                )
        registry = getattr(agent, "registry", None)
        helper = getattr(agent, "native_tool_options", None)
        if registry is not None:
            for name in sorted(registry.list_tools()):
                tool = registry.get_tool(name)
                if tool is None or not getattr(tool, "is_provider_native", False):
                    continue
                schema_fn = getattr(type(tool), "provider_native_option_schema", None)
                try:
                    schema = schema_fn() if callable(schema_fn) else {}
                except Exception:
                    schema = {}
                values = helper.get(name) if helper and schema else {}
                state = tool_switch_state(agent, name)
                natives.append(
                    ModuleEntry(
                        type="native_tool",
                        name=name,
                        description=ModuleWords(
                            {
                                "type": "native_tool",
                                "name": name,
                                "description": getattr(tool, "description", ""),
                            },
                            system_language(),
                        ).about,
                        schema=schema or {},
                        options=values or {},
                        enabled=state["enabled"],
                        priority=None,
                        origin=said_origin(state, say),
                    )
                )
            for entry in agent_tool_inventory(agent):
                tools.append(
                    ModuleEntry(
                        type="tool",
                        name=entry["name"],
                        description=ModuleWords(
                            {**entry, "type": "tool"}, system_language()
                        ).about,
                        schema=entry.get("option_schema", {}),
                        options=entry.get("values", {}),
                        enabled=entry.get("enabled", True),
                        priority=None,
                        origin=said_origin(entry, say),
                    )
                )
        subagents = [
            ModuleEntry(
                type="subagent",
                name=entry["name"],
                description=entry["description"],
                enabled=entry["enabled"],
                origin=entry["origin"]["label"],
            )
            for entry in subagent_inventory(agent)
        ]
        plugins.sort(
            key=lambda m: (
                0 if m.enabled else 1,
                50 if m.priority is None else int(m.priority),
                m.name,
            )
        )
        natives.sort(key=lambda m: m.name)
        tools.sort(key=lambda m: m.name)
        self._entries_by_type = {
            "plugin": plugins,
            "native_tool": natives,
            "tool": tools,
            "subagent": subagents,
        }
        for tid, entries in self._entries_by_type.items():
            cur = self._cursor.get(tid, 0)
            self._cursor[tid] = max(0, min(cur, max(0, len(entries) - 1)))
        if not self._entries_by_type.get(self.active_type):
            for tid in DEFAULT_TAB_ORDER:
                if self._entries_by_type.get(tid):
                    self.active_type = tid
                    break

    def _resolve(self, ref: str) -> ModuleEntry | None:
        flat = [m for entries in self._entries_by_type.values() for m in entries]
        if "/" in ref:
            t, _, n = ref.partition("/")
            for m in flat:
                if m.type == t and m.name == n:
                    return m
            return None
        matches = [m for m in flat if m.name == ref]
        if len(matches) == 1:
            return matches[0]
        return None

    def handle_key(self, key: str) -> bool:
        if not self.visible:
            return False
        if self.mode == "form":
            return self._form_key(key)
        return self._list_key(key)

    def handle_text(self, char: str) -> bool:
        if not self.visible or not char:
            return False
        if self.mode == "form":
            return self._form_text(char)
        # List mode remains modal even when a character has no shortcut.
        if char in ("t", "T"):
            self._toggle_current()
            return True
        return True

    def _list_key(self, key: str) -> bool:
        if key == "escape":
            self.close()
            return True
        if key in ("up", "c-p"):
            self._move(-1)
            return True
        if key in ("down", "c-n"):
            self._move(1)
            return True
        if key == "pageup":
            self._move(-5)
            return True
        if key == "pagedown":
            self._move(5)
            return True
        if key == "tab":
            self._cycle_tab(1)
            return True
        if key in ("s-tab", "backtab"):
            self._cycle_tab(-1)
            return True
        if key == "enter":
            entry = self._current_entry()
            if entry is not None:
                self._open_form_for(entry)
            return True
        return True  # The modal list owns all named keys.

    def _move(self, delta: int) -> None:
        entries = self._entries_by_type.get(self.active_type) or []
        if not entries:
            return
        cur = self._cursor.get(self.active_type, 0)
        self._cursor[self.active_type] = max(0, min(len(entries) - 1, cur + delta))
        self._flash = ""

    def _cycle_tab(self, delta: int) -> None:
        order = list(DEFAULT_TAB_ORDER)
        # Append unknown module types without disturbing stable defaults.
        for t in self._entries_by_type:
            if t not in order:
                order.append(t)
        if not order:
            return
        try:
            idx = order.index(self.active_type)
        except ValueError:
            idx = 0
        idx = (idx + delta) % len(order)
        self.active_type = order[idx]
        self._flash = ""

    def _current_entry(self) -> ModuleEntry | None:
        entries = self._entries_by_type.get(self.active_type) or []
        if not entries:
            return None
        cur = self._cursor.get(self.active_type, 0)
        return entries[max(0, min(cur, len(entries) - 1))]

    def _toggle_current(self) -> None:
        entry = self._current_entry()
        if entry is None or entry.enabled is None:
            return
        agent = self._get_agent()
        if entry.type != "plugin":
            self._toggle_tool(agent, entry)
            return
        mgr = getattr(agent, "plugins", None) if agent else None
        if mgr is None:
            return
        try:
            if mgr.is_enabled(entry.name):
                mgr.disable(entry.name)
                self._flash = say("Plugin '{name}' disabled.", name=entry.name)
            elif mgr.enable(entry.name):
                self._loading = asyncio.ensure_future(mgr.load_pending())
                self._flash = say("Plugin '{name}' enabled.", name=entry.name)
            else:
                self._flash = say("Plugin not found: {name}", name=entry.name)
        except Exception as e:
            self._flash = reason_of(e)
        self._reload()

    def _toggle_tool(self, agent: Any, entry: ModuleEntry) -> None:
        if agent is None:
            return
        try:
            if entry.type == "subagent":
                result = switch_subagent(agent, entry.name, None)
            else:
                result = switch_tool(
                    agent,
                    entry.name,
                    None,
                    provider_native=entry.type == "native_tool",
                )
        except Exception as e:
            self._flash = reason_of(e)
        else:
            sub = entry.type == "subagent"
            on = "Sub-agent '{name}' turned on." if sub else "Tool '{name}' turned on."
            off = (
                "Sub-agent '{name}' turned off."
                if sub
                else "Tool '{name}' turned off, for its sub-agents too."
            )
            turned = say(on if result["enabled"] else off, name=entry.name)
            self._flash = " ".join(filter(None, (turned, result["warning"])))
        self._reload()

    def _open_form_for(self, entry: ModuleEntry) -> None:
        if not entry.schema:
            self._flash = say("{name} has no options", name=entry.name)
            return
        words = ModuleWords({"type": entry.type, "name": entry.name}, system_language())
        fields: list[ModuleFormField] = []
        for key, spec in entry.schema.items():
            spec = spec or {}
            kind = editor_kind(spec)
            current = entry.options.get(key, spec.get("default"))
            value_text = _stringify(current, kind)
            options = (
                [
                    str(v)
                    for v in (spec.get("values") or [])
                    if str(v) not in (spec.get("disabled_values") or {})
                ]
                if kind == "enum"
                else None
            )
            fields.append(
                ModuleFormField(
                    label=words.option(key, "label") or key,
                    key=key,
                    kind=kind,
                    value=value_text,
                    options=options,
                    unavailable={
                        str(k): str(v)
                        for k, v in (spec.get("disabled_values") or {}).items()
                    },
                    doc=words.option(key, "doc") or spec.get("doc") or "",
                    minimum=spec.get("min"),
                    maximum=spec.get("max"),
                )
            )
        self._form = ModuleFormState(
            module_key=module_key(entry),
            title=f"{entry.type}/{entry.name}",
            fields=fields,
        )
        self.mode = "form"
        self._flash = ""

    def _form_current(self) -> ModuleFormField | None:
        if self._form is None or not self._form.fields:
            return None
        return self._form.fields[self._form.cursor]

    def _form_key(self, key: str) -> bool:
        if self._form is None:
            return False
        if key == "escape":
            self._form = None
            self.mode = "list"
            self._reload()
            return True
        if key in ("tab", "down"):
            self._form.cursor = (self._form.cursor + 1) % len(self._form.fields)
            return True
        if key in ("s-tab", "backtab", "up"):
            self._form.cursor = (self._form.cursor - 1) % len(self._form.fields)
            return True
        if key == "left":
            fld = self._form_current()
            if fld is not None:
                self._cycle_field(fld, -1)
            return True
        if key == "right":
            fld = self._form_current()
            if fld is not None:
                self._cycle_field(fld, +1)
            return True
        if key in ("backspace", "c-h"):
            fld = self._form_current()
            if fld is not None and not fld.options and fld.value:
                fld.value = fld.value[:-1]
                fld.error = ""
            return True
        if key == "enter":
            if self._form.cursor < len(self._form.fields) - 1:
                self._form.cursor += 1
                return True
            self._form_submit()
            return True
        return True

    def _form_text(self, char: str) -> bool:
        if self._form is None:
            return False
        fld = self._form_current()
        if fld is None:
            return True
        if fld.options:
            for opt in fld.options:
                if opt.lower().startswith(char.lower()):
                    fld.value = opt
                    fld.error = ""
                    return True
            return True
        if fld.kind == "bool":
            lc = char.lower()
            if lc in ("y", "t", "1"):
                fld.value = "true"
                fld.error = ""
            elif lc in ("n", "f", "0"):
                fld.value = "false"
                fld.error = ""
            return True
        if fld.kind in ("int", "float"):
            # Floats additionally accept decimal and exponent notation.
            allowed = set("0123456789-+")
            if fld.kind == "float":
                allowed |= set(".eE")
            if char in allowed:
                fld.value += char
                fld.error = ""
            return True
        fld.value += char
        fld.error = ""
        return True

    def _cycle_field(self, fld: ModuleFormField, delta: int) -> None:
        if not fld.options:
            return
        if fld.value in fld.options:
            i = fld.options.index(fld.value)
        else:
            i = 0
        fld.value = fld.options[(i + delta) % len(fld.options)]
        fld.error = ""

    def _form_submit(self) -> None:
        if self._form is None:
            return
        agent = self._get_agent()
        if agent is None:
            self._form.message = say("There is no creature here.")
            return
        # Resolve by stable key because inventory ordering may change after reload.
        target: ModuleEntry | None = None
        for entries in self._entries_by_type.values():
            for m in entries:
                if module_key(m) == self._form.module_key:
                    target = m
                    break
            if target is not None:
                break
        if target is None:
            self._form.message = say(
                "{name} is not there any more", name=self._form.title
            )
            return
        payload: dict[str, Any] = {}
        for fld in self._form.fields:
            try:
                payload[fld.key] = _coerce(fld)
            except ValueError as exc:
                fld.error = str(exc)
                self._form.message = f"{fld.label}: {exc}"
                return
        diff = {
            k: v
            for k, v in payload.items()
            if json.dumps(v, sort_keys=True, default=str)
            != json.dumps(target.options.get(k), sort_keys=True, default=str)
        }
        if not diff:
            self._form = None
            self.mode = "list"
            self._flash = say("nothing changed")
            self._reload()
            return
        try:
            if target.type == "plugin":
                helper = getattr(agent, "plugin_options", None)
                if helper is None:
                    raise RuntimeError("agent has no plugin_options helper")
                helper.set(target.name, diff)
            elif target.type == "native_tool":
                helper = getattr(agent, "native_tool_options", None)
                if helper is None:
                    raise RuntimeError("agent has no native_tool_options helper")
                merged = dict(helper.get(target.name))
                merged.update(diff)
                helper.set(target.name, merged)
            elif target.type == "tool":
                helper = getattr(agent, "tool_options", None)
                if helper is None:
                    raise RuntimeError("agent has no tool_options helper")
                helper.set(target.name, diff)
            else:
                raise ValueError(f"Unsupported module type: {target.type!r}")
        except Exception as e:
            self._form.message = say("not saved: {why}", why=reason_of(e))
            return
        self._form = None
        self.mode = "list"
        self._flash = say("saved as {name}", name=target.name)
        self._reload()

    def render(self, width: int) -> str:
        return render_overlay(self, width)


def _stringify(value: Any, kind: str) -> str:
    """Render a stored option value as the editable text the form shows."""
    if value is None:
        return ""
    if kind == "bool":
        return "true" if bool(value) else "false"
    if kind == "list":
        if isinstance(value, list):
            return "\n".join(str(v) for v in value)
        return str(value)
    if kind == "dict":
        try:
            return json.dumps(value, indent=2) if value else ""
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def _coerce(fld: ModuleFormField) -> Any:
    """Coerce editable text to the field's typed option value."""
    text = (fld.value or "").strip()
    kind = fld.kind
    if kind == "enum":
        if not text:
            return None
        return text
    if kind == "string":
        return text or None
    if kind == "bool":
        if not text:
            return None
        if text.lower() in ("true", "yes", "y", "1", "on"):
            return True
        if text.lower() in ("false", "no", "n", "0", "off"):
            return False
        raise ValueError(say("true or false is needed here"))
    if kind == "int":
        if not text:
            return None
        try:
            v = int(text)
        except ValueError as exc:
            raise ValueError(say("takes a whole number")) from exc
        _check_range(v, fld)
        return v
    if kind == "float":
        if not text:
            return None
        try:
            v = float(text)
        except ValueError as exc:
            raise ValueError(say("takes a number")) from exc
        _check_range(v, fld)
        return v
    if kind == "list":
        if not text:
            return []
        return [s.strip() for s in text.split("\n") if s.strip()]
    if kind == "dict":
        if not text:
            return None
        try:
            return json.loads(text)
        except (TypeError, ValueError) as exc:
            raise ValueError(say("this is not valid JSON: {why}", why=exc)) from exc
    return text or None


def _check_range(v: float | int, fld: ModuleFormField) -> None:
    if fld.minimum is not None and v < fld.minimum:
        raise ValueError(say("takes a number from {low}", low=fld.minimum))
    if fld.maximum is not None and v > fld.maximum:
        raise ValueError(say("takes a number to {high}", high=fld.maximum))
