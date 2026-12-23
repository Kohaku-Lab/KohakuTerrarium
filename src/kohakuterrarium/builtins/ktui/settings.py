"""ktui's and KT's settings: what they are now, and setting them. The Settings page shows them;
inline, ``/config`` (``/settings``) lists them in one categorised picker.

The same picker as ``/model``, docked at the input with a section column:

    display    layout, colours, tool-call detail: ←/→ changes, enter applies (remembered)
    models     the session's model (opens /model) and the default for new sessions
    keys       API keys per provider: enter asks for the key (typed hidden; empty removes)
    providers  backends: enter signs in, edits or deletes; "+ add a provider"
    your models  presets: default, edit, delete; "+ add a model"
    spawning   how many creatures may live below one: enter opens a form
    logs       after how many days log files are deleted: enter opens a form
    mcp        MCP servers: edit, delete; "+ add an MCP server"

Everything persists through the same functions as ``kt config`` and the web settings page
(``config_edit.py`` holds the editors, ``sign_in.py`` asks for credentials).
"""

from collections.abc import Callable
from dataclasses import asdict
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
from kohakuterrarium.builtins.ktui.models.items import model_id
from kohakuterrarium.builtins.ktui.models.picker import ModelPicker
from kohakuterrarium.builtins.ktui.models.sources import LocalModels, source_for
from kohakuterrarium.builtins.ktui.pages.graph import growth
from kohakuterrarium.builtins.ktui.sign_in import KEYLESS, signs_in_with_browser
from kohakuterrarium.core.config.types import UNLIMITED
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    get_api_key,
)
from kohakuterrarium.llm.profiles.compact_model import get_compact_model
from kohakuterrarium.llm.profiles.resolve import get_default_model, load_backends
from kohakuterrarium.studio.identity.codex.oauth import get_status
from kohakuterrarium.studio.identity.llm.default import (
    choose_compact_model,
    resolve_and_set_default,
)
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.terrarium.spawn.settings import (
    SpawnSettings,
    load_settings,
    save_settings,
)
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

# how the setting reads while no model for compaction is chosen
OWN = "the creature's own model"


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
                "approvals",
                "spawning",
                "logs",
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
            case "approvals":
                return [self._approvals_item()]
            case "spawning":
                return [_spawning_item()]
            case "logs":
                return [_logs_item()]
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
            default, compact = get_default_model(), get_compact_model()
        except Exception:
            default = compact = ""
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
            {
                "label": "Model for compaction",
                "detail": f"{compact or OWN} · summarizes older messages",
                "value": "model:compaction",
                "group": "models",
            },
        ]

    def _approvals_item(self) -> dict:
        if approvals.asks():
            label, detail, value = (
                "Never ask again",
                "no creature asks any more",
                "free",
            )
        else:
            label, detail, value = "Ask again", "in sessions started from now on", "ask"
        value = f"approvals:{value}"
        return {"label": label, "detail": detail, "value": value, "group": "approvals"}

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
            case "model" if rest == "compaction":
                await self._compact_model()
            case "model":
                await self._default_model()
            case "key":
                await shell.sign_in.key(rest)
            case "login":
                await shell.sign_in.provider(rest)
            case "approvals":
                await self.set_approvals(rest)
            case "spawning":
                await self.set_spawning()
            case "logs":
                await self.set_logs()

    async def set_approvals(self, choice: str) -> None:
        """Whether creatures ask before changes, in the KT that runs this session."""
        if getattr(self.shell.engine, "keeps_running", False):
            path = "/api/setup/approvals"
            await self.shell.engine.session.post(path, {"choice": choice})
        else:
            SetupFlow().choose_approvals(choice)
        said = {
            "free": "creatures no longer ask before they change something",
            "ask": "creatures ask before they change something, in new sessions",
        }
        self.shell.app.notify(said[choice], "success")

    async def set_spawning(self) -> None:
        """How many creatures may live below one, in the KT that runs this session."""
        engine = self.shell.engine
        remote = engine.session if getattr(engine, "keeps_running", False) else None
        path = "/api/settings/spawn"
        told = await remote.get(path) if remote else asdict(load_settings())
        first = None if told["first"] == UNLIMITED else told["first"]
        fields = growth.line_fields(first, told["ratio"], "one a privileged one made")
        values = await self.shell.forms.ask("Spawned creatures", fields)
        limits = growth.changed(fields, values) if values else {}
        if not limits:
            return
        if remote:
            told = await remote.put(path, limits)
        else:
            told = asdict(save_settings(limits))
        said = SpawnSettings(**told).in_words
        self.shell.app.notify(f"below each, by generation: {said}", "success")

    async def set_logs(self) -> None:
        """How long log files are kept, by the KT that runs this session."""
        engine = self.shell.engine
        remote = engine.session if getattr(engine, "keeps_running", False) else None
        path = "/api/settings/logs"
        if remote:
            days = (await remote.get(path))["keep_days"]
        else:
            days = log_files.load_settings().keep_days
        hint = "days after its last line; 0 keeps all"
        field = {"name": "keep_days", "label": "Days", "value": str(days), "hint": hint}

        async def save(values: dict[str, str]) -> dict[str, str]:
            typed = values["keep_days"].strip()
            if not typed.isdecimal():
                return {"keep_days": "is a whole number of days, or 0"}
            told = {"keep_days": int(typed)}
            if remote:
                await remote.put(path, told)
            else:
                log_files.save_settings(told)
            return {}

        values = await self.shell.forms.ask("Log files", [field], save)
        if values:
            said = _kept(int(values["keep_days"]))
            self.shell.app.notify(f"log files: {said}", "success")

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
            current = get_default_model()
        except Exception as exc:
            shell.app.notify(f"could not list models: {exc}", "error")
            return
        # the same picker as /model: ←/→ choose the variations stored with the default
        title = f"Default model · now {current or '(none)'}"
        selector = await ModelPicker(shell, LocalModels(), title, current).choose()
        if selector:
            self.use_default(selector)

    async def _compact_model(self) -> None:
        """Asks whether another model writes the summaries, and which."""
        shell, current = self.shell, get_compact_model()
        items = [
            {"label": "The creature's own model", "value": "own"},
            {
                "label": "Another model…",
                "value": "other",
                "detail": current or "tried: openrouter/deepseek-v4.1-flash-1214",
            },
        ]
        items[bool(current)]["current"] = True
        answer = await shell.panel(Picker(items=items, title="Model for compaction"))
        if answer == "own":
            self.use_for_compaction("")
        elif answer == "other":
            title = f"Model for compaction · now {current or OWN}"
            selector = await ModelPicker(shell, LocalModels(), title, current).choose()
            if selector:
                self.use_for_compaction(selector)

    def use_default(self, selector: str) -> None:
        """Makes a model, by its id, the one new creatures start with."""
        self._keep_model("default model", resolve_and_set_default, selector)

    def use_for_compaction(self, selector: str) -> None:
        """Makes a model write the summaries of every creature, ``""`` its own."""
        self._keep_model("model for compaction", choose_compact_model, selector)

    def _keep_model(
        self, what: str, save: Callable[[str], tuple[str, str | None]], selector: str
    ) -> None:
        shell = self.shell
        try:
            # validates the selector and stores it with its variations, as `kt model default`
            identifier, error = save(selector)
        except Exception as exc:
            identifier, error = "", str(exc)
        if error:
            shell.app.notify(f"{what} not saved: {error}", "error")
            return
        shell.app.notify(f"{what}: {identifier or OWN}", "success")

    # -- /model, /theme, /renderer --------------------------------------

    async def pick_model(self, entry: Any) -> None:
        """The presets and each provider's own list: filter, ←/→ variations, enter applies
        through /model."""
        current = model_id(entry.agent)
        title = f"Model · {entry.view.name} · now {current or '?'}"
        source = source_for(entry.agent)
        selector = await ModelPicker(self.shell, source, title, current).choose()
        if selector:
            await self.use_model(entry, selector)

    async def use_model(
        self, entry: Any, selector: str, *, quiet: bool = False
    ) -> None:
        """Switches ``entry`` to a model by its id. The conversation on screen says so; for
        another creature, or on a page, a notice does; ``quiet`` tells only a failure.
        """
        shell, text = self.shell, f"/model {selector}"
        if not quiet and entry is shell.focused and shell.chrome.page == "chat":
            await shell.command(text)
            return
        result = await entry.agent._try_slash_command_text(text)
        error = getattr(result, "error", None)
        now = model_id(entry.agent)
        entry.view.usage.model = now or entry.view.usage.model
        said = f"model not switched: {error}" if error else f"uses {now}"
        if error or not quiet:
            level = "error" if error else "success"
            shell.app.notify(f"{entry.view.name} {said}", level)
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


def _spawning_item() -> dict:
    return {
        "label": "By generation",
        "detail": load_settings().in_words,
        "value": "spawning:",
        "group": "spawning",
    }


def _logs_item() -> dict:
    return {
        "label": "Log files",
        "detail": _kept(log_files.load_settings().keep_days),
        "value": "logs:",
        "group": "logs",
    }


def _kept(days: int) -> str:
    """What becomes of old log files, in words."""
    if days == log_files.KEEP_ALL:
        return "all are kept"
    return f"deleted {days} {'day' if days == 1 else 'days'} after their last line"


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
