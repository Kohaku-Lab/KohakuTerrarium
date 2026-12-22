"""ktui's and KT's settings: what they are now, and setting them. The Settings page shows them;
inline, ``/config`` (``/settings``) lists them in one categorised picker.

The same picker as ``/model``, docked at the input with a section column:

    display    layout, colours, tool-call detail: ←/→ changes, enter applies (remembered)
    models     the session's model (opens /model) and the default for new sessions
    keys       API keys per provider: enter asks for the key (typed hidden; empty removes)
    providers  backends: enter signs in, edits or deletes; "+ add a provider"
    your models  presets: default, edit, delete; "+ add a model"
    mcp        MCP servers: edit, delete; "+ add an MCP server"

Everything persists through the same functions as ``kt config`` and the web settings page
(``config_edit.py`` holds the editors, ``sign_in.py`` asks for credentials).
"""

from typing import TYPE_CHECKING, Any

from kohakutui import THEMES
from kohakutui.ui import Picker

from kohakuterrarium.builtins.ktui.config import LINKS, RENDERERS, VERBOSITY
from kohakuterrarium.builtins.ktui.config_edit import (
    mcp_rows,
    model_rows,
    provider_rows,
)
from kohakuterrarium.builtins.ktui.frame.look import paint
from kohakuterrarium.builtins.ktui.models import model_id, model_items, selector_of
from kohakuterrarium.builtins.ktui.sign_in import KEYLESS, signs_in_with_browser
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    get_api_key,
)
from kohakuterrarium.llm.profiles.resolve import get_default_model, load_backends
from kohakuterrarium.llm.profiles.resolve import list_all as list_all_presets
from kohakuterrarium.studio.identity.codex.oauth import get_status
from kohakuterrarium.studio.identity.llm.default import resolve_and_set_default
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)


def mask(key: str) -> str:
    if not key:
        return "(not set)"
    return f"{key[:4]}…{key[-4:]}" if len(key) > 8 else "•" * len(key)


class Settings:
    """Builds ``/config``'s items and applies the chosen one."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    def items(self) -> list[dict]:
        """Every setting, by group."""
        return [
            item
            for group in (
                "display",
                "models",
                "keys",
                "providers",
                "your models",
                "mcp",
            )
            for item in _safe(lambda: self.items_of(group), group)
        ]

    def items_of(self, group: str) -> list[dict]:
        """The settings of one group."""
        match group:
            case "display":
                return self._display_items()
            case "models":
                return self._model_items()
            case "keys":
                return self._key_items()
        rows = {"providers": provider_rows, "your models": model_rows, "mcp": mcp_rows}
        return [{**row, "group": group} for row in rows[group]()]

    def _display_items(self) -> list[dict]:
        config = self.shell.config
        items: list[dict] = [
            _choice(
                "Layout",
                "renderer",
                RENDERERS,
                config.renderer,
                "inline · hybrid (inline, panels full screen) · fullscreen",
            ),
            _choice("Theme", "theme", list(THEMES), config.theme, ""),
            _choice(
                "Tool calls",
                "verbosity",
                VERBOSITY,
                config.verbosity,
                "high lists every call open, without batching (new sessions)",
            ),
            _choice(
                "Links",
                "links",
                LINKS,
                config.links,
                "osc8 clickable · text writes name (url) · applies on next start",
            ),
        ]
        labels = {
            "title": (
                "Window title",
                "the terminal title follows what the session does",
            ),
            "notify_waiting": (
                "Notify: waiting",
                "a notification when an approval waits",
            ),
            "notify_done": ("Notify: finished", "a notification when a turn ends"),
            "bell": ("Bell", "a bell with each notification"),
        }
        for key, (label, hint) in labels.items():
            on = "on" if config.attention.get(key, True) else "off"
            items.append(_choice(label, f"attention.{key}", ["on", "off"], on, hint))
        return items

    def _model_items(self) -> list[dict]:
        entry = self.shell.focused
        try:
            default = get_default_model()
        except Exception:
            default = ""
        return [
            {
                "label": "Session model",
                "detail": entry.view.usage.model or "?",
                "value": "model:session",
                "group": "models",
            },
            {
                "label": "Default model",
                "detail": f"{default or '(none)'} · for new sessions",
                "value": "model:default",
                "group": "models",
            },
        ]

    def _key_items(self) -> list[dict]:
        items = []
        backends = load_backends()
        names = sorted(set(backends) | set(PROVIDER_KEY_MAP))
        for name in names:
            backend = backends.get(name)
            if backend is not None and backend.backend_type in KEYLESS:
                continue
            if signs_in_with_browser(backend):
                known = bool(get_status()["authenticated"])
                detail = "signed in" if known else "not signed in"
                value = "login:codex"
            else:
                env = (backend.api_key_env if backend else "") or PROVIDER_KEY_MAP.get(
                    name, ""
                )
                key = get_api_key(name)
                known = bool(key)
                detail = mask(key) + (f" · {env}" if env else "")
                value = f"key:{name}"
            items.append(
                {
                    "label": name,
                    "detail": detail,
                    "value": value,
                    "group": "keys",
                    "known": known,
                }
            )
        return items

    async def open(self, group: str | None = None) -> None:
        """``/config``: every setting in one list, opened on ``group``."""
        shell = self.shell
        spec = Picker(
            items=self.items(),
            title="Settings · ←→ change · enter apply",
            placeholder="type to filter settings",
            sidebar=True,
            section=group,
            max_visible=10,
        )
        answer = await shell.panel(spec)
        if not answer:
            return
        value = answer.get("value") if isinstance(answer, dict) else answer
        choices = answer.get("choices", {}) if isinstance(answer, dict) else {}
        kind, _, rest = str(value).partition(":")
        if kind == "set":
            await self.apply(rest, str(choices.get(rest, "")))
        else:
            await self.act(str(value))

    async def act(self, value: str) -> None:
        """Acts on a settings entry that is not a choice (the picker and the Settings page)."""
        shell = self.shell
        kind, _, rest = value.partition(":")
        match kind:
            case "cfg":
                await shell.config_edit.act(rest)
            case "model" if rest == "session":
                await self.pick_model(shell.focused)
            case "model":
                await self._default_model()
            case "key":
                await shell.sign_in.key(rest)
            case "login":
                await shell.sign_in.provider(rest)

    async def apply(self, name: str, option: str) -> None:
        """Sets a display choice (``renderer``, ``theme``, ``verbosity``, ``links``)."""
        shell = self.shell
        match name:
            case "renderer":
                self.set_renderer(option)
            case "theme":
                await self.choose_theme(option)
            case "verbosity" if option in VERBOSITY:
                shell.config.verbosity = option
                shell.config.save()
                shell.app.notify(
                    f"tool calls: {option} · applies to new sessions", "success"
                )
            case attention if attention.startswith("attention."):
                key = attention.removeprefix("attention.")
                shell.config.attention[key] = option == "on"
                shell.config.save()
                if key == "title":
                    shell.attention.update(force=True)
            case "links" if option in LINKS:
                shell.config.links = option
                shell.config.save()
                shell.app.notify(f"links: {option} · applies on next start", "success")

    async def _default_model(self) -> None:
        shell = self.shell
        try:
            presets = list_all_presets()
            current = get_default_model()
        except Exception as exc:
            shell.app.notify(f"could not list models: {exc}", "error")
            return
        # the same picker as /model: ←/→ choose the variations stored with the default
        spec = Picker(
            items=model_items(presets, current),
            title=f"Default model · now {current or '(none)'}",
            placeholder="type to filter by provider or model",
            sidebar=True,
            max_visible=10,
        )
        selector = selector_of(await shell.panel(spec))
        if selector:
            self.use_default(selector)

    def use_default(self, selector: str) -> None:
        """Makes a model, by its id, the one new creatures start with."""
        shell = self.shell
        try:
            # validates the selector and stores it with its variations, as `kt model default`
            identifier, error = resolve_and_set_default(selector)
        except Exception as exc:
            identifier, error = "", str(exc)
        if error or not identifier:
            shell.app.notify(f"default model not saved: {error}", "error")
            return
        shell.app.notify(f"default model: {identifier}", "success")

    # -- /model, /theme, /renderer --------------------------------------

    async def pick_model(self, entry: Any) -> None:
        """kt-cli's model picker: filter, ←/→ variations, enter applies through /model."""
        try:
            presets = list_all_presets()
        except Exception as exc:
            entry.view.render("error", f"could not list models: {exc}")
            return
        items = model_items(presets, model_id(entry.agent))
        if not items:
            self.shell.app.notify("no models configured", "warning")
            return
        title = f"Model · {entry.view.name} · now {model_id(entry.agent) or '?'}"
        spec = Picker(
            items=items,
            title=title,
            placeholder="type to filter by provider or model",
            max_visible=10,
            sidebar=True,
        )
        answer = await self.shell.panel(spec)
        selector = selector_of(answer)
        if selector:
            await self.use_model(entry, selector)

    async def use_model(self, entry: Any, selector: str) -> None:
        """Switches ``entry`` to a model by its id. The conversation on screen says so; for
        another creature, or on a page, a notice does."""
        shell, text = self.shell, f"/model {selector}"
        if entry is shell.focused and shell.chrome.page == "chat":
            await shell.command(text)
            return
        result = await entry.agent._try_slash_command_text(text)
        error = getattr(result, "error", None)
        now = model_id(entry.agent)
        entry.view.usage.model = now or entry.view.usage.model
        said = f"model not switched: {error}" if error else f"uses {now}"
        shell.app.notify(f"{entry.view.name} {said}", "error" if error else "success")
        shell.refresh()

    async def choose_theme(self, name: str) -> None:
        if not name:
            current = self.shell.config.theme
            items = [{"label": t, "value": t, "current": t == current} for t in THEMES]
            name = await self.shell.panel(Picker(items=items, title="Theme")) or ""
        if name not in THEMES:
            if name:
                self.shell.app.notify(f"unknown theme {name!r}", "error")
            return
        paint(self.shell.app, name)
        self.shell.config.theme = name
        self.shell.config.save()
        self.shell.app.notify(f"theme: {name}", "success")

    def set_renderer(self, name: str) -> None:
        if name not in RENDERERS:
            self.shell.app.notify(
                f"renderer: {self.shell.config.renderer} · choose {' | '.join(RENDERERS)}",
                "info",
            )
            return
        self.shell.config.renderer = name
        self.shell.config.save()
        self.shell.set_mode("fullscreen" if name == "fullscreen" else "inline")
        self.shell.app.notify(f"renderer: {name} (remembered)", "success")


def _choice(label: str, name: str, options: Any, current: str, detail: str) -> dict:
    return {
        "label": label,
        "detail": detail or None,
        "value": f"set:{name}",
        "group": "display",
        "choices": [[name, list(options)]],
        "chosen": {name: current},
    }


def _safe(build: Any, section: str) -> list[dict]:
    """A section that fails to load is left out (logged), never breaks the picker."""
    try:
        return build()
    except Exception as exc:
        logger.warning("ktui settings section failed", section=section, error=str(exc))
        return []
