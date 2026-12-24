"""ktui's and KT's settings: what they are now, and setting them. The Settings page shows them;
inline, ``/config`` (``/settings``) lists them in one categorised picker.

The list is docked at the input with a section column:

    display    layout, colours, tool-call detail: enter switches, or lists the options (remembered)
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

from kohakutui.ui import Picker

from kohakuterrarium.builtins.ktui.config import (
    LANGUAGES,
    LINKS,
    RENDERERS,
    VERBOSITY,
)
from kohakuterrarium.builtins.ktui.config_edit import (
    mcp_rows,
    model_rows,
    provider_rows,
)
from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.frame.look import CHOICES, paint
from kohakuterrarium.builtins.ktui.models.items import model_id
from kohakuterrarium.builtins.ktui.models.picker import ModelPicker
from kohakuterrarium.builtins.ktui.models.sources import LocalModels, source_for
from kohakuterrarium.builtins.ktui.pages.graph import growth
from kohakuterrarium.builtins.ktui.pages.settings.rows import option_name
from kohakuterrarium.builtins.ktui.sign_in import KEYLESS, signs_in_with_browser
from kohakuterrarium.builtins.ktui.words import many, say
from kohakuterrarium.core.config.types import UNLIMITED
from kohakuterrarium.llm.profiles.api_keys import (
    NO_KEY,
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

# groups whose heading is not their name
GROUP_NAMES = {"approvals": "asking", "keys": "API keys", "mcp": "MCP servers"}
# how the setting reads while no model for compaction is chosen
OWN = "the creature's own model"
EACH_FIRST = "how many may be alive below each one a privileged one made"


def mask(key: str) -> str:
    if not key:
        return say("(not set)")
    if key == NO_KEY:
        return say("needs no key")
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
                say("Layout"),
                "renderer",
                RENDERERS,
                config.renderer,
                say("inline · hybrid (inline, panels full screen) · fullscreen"),
            ),
            _choice(
                say("Theme"),
                "theme",
                CHOICES,
                config.theme,
                say("auto follows the terminal"),
            ),
            _choice(
                say("Language"),
                "language",
                LANGUAGES,
                config.language,
                say("auto follows this computer"),
            ),
            _choice(
                say("Tool calls"),
                "verbosity",
                VERBOSITY,
                config.verbosity,
                say("high lists every call open, without batching (new sessions)"),
            ),
            _choice(
                say("Links"),
                "links",
                LINKS,
                config.links,
                say("osc8 clickable · text writes name (url) · applies on next start"),
            ),
        ]
        labels = {
            "title": (
                say("Window title"),
                say("the terminal title follows what the session does"),
            ),
            "notify_waiting": (
                say("Notify: waiting"),
                say("a notification when an approval waits"),
            ),
            "notify_done": (
                say("Notify: finished"),
                say("a notification when a turn ends"),
            ),
            "bell": (say("Bell"), say("a bell with each notification")),
        }
        for key, (label, hint) in labels.items():
            on = "on" if config.attention.get(key, True) else "off"
            name = f"attention.{key}"
            items.append(_choice(label, name, ["on", "off"], on, hint))
        return items

    def _model_items(self) -> list[dict]:
        entry = self.shell.focused
        try:
            default, compact = get_default_model(), get_compact_model()
        except Exception:
            default = compact = ""
        return [
            {
                "label": say("Session model"),
                "detail": self.shell.models.called(entry.view.usage.model) or "?",
                "value": "model:session",
                "group": "models",
            },
            {
                "label": say("Default model"),
                "detail": f"{self.shell.models.called(default) or say('(none)')} · {say('for new sessions')}",
                "value": "model:default",
                "group": "models",
            },
            {
                "label": say("Model for compaction"),
                "detail": f"{compact or say(OWN)} · {say('summarizes older messages')}",
                "value": "model:compaction",
                "group": "models",
            },
        ]

    def _approvals_item(self) -> dict:
        if approvals.asks():
            label, detail, value = (
                say("Never ask again"),
                say("no creature asks any more"),
                "free",
            )
        else:
            label, detail, value = (
                say("Ask again"),
                say("in sessions started from now on"),
                "ask",
            )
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
                detail = say("signed in") if known else say("not signed in")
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
        """``/config``: every setting in one list, opened on ``group``. After a display setting
        changed the list is back, on that setting."""
        shell, changed = self.shell, ""
        while True:
            items = {item["value"]: item for item in self.items()}
            spec = Picker(
                items=[_shown(item, changed) for item in items.values()],
                title=say("Settings"),
                placeholder=say("type to filter settings"),
                sidebar=True,
                section=say(GROUP_NAMES.get(group, group)) if group else None,
                max_visible=10,
            )
            value = str(await shell.panel(spec) or "")
            kind, _, name = value.partition(":")
            if kind != "set":
                break
            if option := await self._option(items[value]):
                await self.apply(name, option)
                if name == "renderer":
                    return
            changed, group = value, None
        if value:
            await self.act(value)

    async def _option(self, item: dict) -> str:
        """The new value of a display setting: the other one of two, else the one chosen in a
        list; empty when none was."""
        [[name, options]] = item["choices"]
        now = item["chosen"][name]
        if len(options) == 2:
            return next(option for option in options if option != now)
        rows = [
            {"label": option_name(name, o), "value": o, "current": o == now}
            for o in options
        ]
        said = " · ".join(filter(None, (item["label"], item["detail"])))
        title = one_line(said, self.shell.size[0] - 4)
        picker = Picker(items=rows, title=title, placeholder=" ", esc=say("back"))
        return str(await self.shell.panel(picker) or "")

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
            "free": say("creatures no longer ask before they change something"),
            "ask": say("creatures ask before they change something, in new sessions"),
        }
        self.shell.app.notify(say(said[choice]), "success")

    async def set_spawning(self) -> None:
        """How many creatures may live below one, in the KT that runs this session."""
        engine = self.shell.engine
        remote = engine.session if getattr(engine, "keeps_running", False) else None
        path = "/api/settings/spawn"
        told = await remote.get(path) if remote else asdict(load_settings())
        first = None if told["first"] == UNLIMITED else told["first"]
        fields = growth.line_fields(first, told["ratio"], say(EACH_FIRST))
        values = await self.shell.forms.ask(say("Spawned creatures"), fields)
        limits = growth.changed(fields, values) if values else {}
        if not limits:
            return
        if remote:
            told = await remote.put(path, limits)
        else:
            told = asdict(save_settings(limits))
        said = _by_generation(SpawnSettings(**told))
        self.shell.app.notify(
            say("below each, by generation: {limits}", limits=said), "success"
        )

    async def set_logs(self) -> None:
        """How long log files are kept, by the KT that runs this session."""
        engine = self.shell.engine
        remote = engine.session if getattr(engine, "keeps_running", False) else None
        path = "/api/settings/logs"
        if remote:
            days = (await remote.get(path))["keep_days"]
        else:
            days = log_files.load_settings().keep_days
        hint = say("days after its last line; 0 keeps all")
        field = {
            "name": "keep_days",
            "label": say("Days"),
            "value": str(days),
            "hint": hint,
        }

        async def save(values: dict[str, str]) -> dict[str, str]:
            typed = values["keep_days"].strip()
            if not typed.isdecimal():
                return {"keep_days": say("is a whole number of days, or 0")}
            told = {"keep_days": int(typed)}
            if remote:
                await remote.put(path, told)
            else:
                log_files.save_settings(told)
            return {}

        values = await self.shell.forms.ask(say("Log files"), [field], save)
        if values:
            said = _kept(int(values["keep_days"]))
            self.shell.app.notify(say("log files: {kept}", kept=said), "success")

    async def apply(self, name: str, option: str) -> None:
        """Sets a display choice (``renderer``, ``theme``, ``verbosity``, ``links``)."""
        shell = self.shell
        match name:
            case "renderer":
                self.set_renderer(option)
            case "theme":
                await self.choose_theme(option)
            case "language" if option in LANGUAGES:
                self.choose_language(option)
            case "verbosity" if option in VERBOSITY:
                shell.config.verbosity = option
                shell.config.save()
                shell.app.notify(
                    say(
                        "tool calls: {option} · applies to new sessions",
                        option=option_name(name, option),
                    ),
                    "success",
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
                shell.app.notify(
                    say(
                        "links: {option} · applies on next start",
                        option=option_name(name, option),
                    ),
                    "success",
                )

    async def _default_model(self) -> None:
        shell = self.shell
        try:
            current = get_default_model()
        except Exception as exc:
            shell.app.notify(say("could not list models: {why}", why=exc), "error")
            return
        # the same picker as /model: ←/→ choose the variations stored with the default
        title = say("Default model · now {model}", model=current or say("(none)"))
        selector = await ModelPicker(shell, LocalModels(), title, current).choose()
        if selector:
            self.use_default(selector)

    async def _compact_model(self) -> None:
        """Asks whether another model writes the summaries, and which."""
        shell, current = self.shell, get_compact_model()
        items = [
            {"label": say("The creature's own model"), "value": "own"},
            {
                "label": say("Another model…"),
                "value": "other",
                "detail": current
                or say("tried: {model}", model="openrouter/deepseek-v4.1-flash-1214"),
            },
        ]
        items[bool(current)]["current"] = True
        answer = await shell.panel(
            Picker(items=items, title=say("Model for compaction"))
        )
        if answer == "own":
            self.use_for_compaction("")
        elif answer == "other":
            title = say("Model for compaction · now {model}", model=current or say(OWN))
            selector = await ModelPicker(shell, LocalModels(), title, current).choose()
            if selector:
                self.use_for_compaction(selector)

    def use_default(self, selector: str) -> None:
        """Makes a model, by its id, the one new creatures start with."""
        self._keep_model(
            (say("default model: {model}"), say("default model not saved: {why}")),
            resolve_and_set_default,
            selector,
        )

    def use_for_compaction(self, selector: str) -> None:
        """Makes a model write the summaries of every creature, ``""`` its own."""
        self._keep_model(
            (
                say("model for compaction: {model}"),
                say("model for compaction not saved: {why}"),
            ),
            choose_compact_model,
            selector,
        )

    def _keep_model(
        self,
        said: tuple[str, str],
        save: Callable[[str], tuple[str, str | None]],
        selector: str,
    ) -> None:
        """Stores a model; ``said``: that it is stored, and that it is not."""
        kept, not_kept = said
        shell = self.shell
        try:
            # validates the selector and stores it with its variations, as `kt model default`
            identifier, error = save(selector)
        except Exception as exc:
            identifier, error = "", str(exc)
        if error:
            shell.app.notify(say(not_kept, why=error), "error")
            return
        shell.app.notify(say(kept, model=identifier or say(OWN)), "success")

    # -- /model, /theme, /renderer --------------------------------------

    async def pick_model(self, entry: Any) -> None:
        """The presets and each provider's own list: filter, ←/→ variations, enter applies
        through /model."""
        current = model_id(entry.agent)
        title = say(
            "Model · {name} · now {model}", name=entry.view.name, model=current or "?"
        )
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
        said = (
            say("{name}: model not switched: {why}")
            if error
            else say("{name} uses {model}")
        )
        if error or not quiet:
            told = say(said, name=entry.view.name, why=error, model=now)
            shell.app.notify(told, "error" if error else "success")
        shell.refresh()

    async def choose_theme(self, name: str) -> None:
        if not name:
            current = self.shell.config.theme
            items = [
                {"label": option_name("theme", t), "value": t, "current": t == current}
                for t in CHOICES
            ]
            name = await self.shell.panel(Picker(items=items, title=say("Theme"))) or ""
        if name not in CHOICES:
            if name:
                self.shell.app.notify(
                    say("unknown theme {name}", name=repr(name)), "error"
                )
            return
        paint(self.shell.app, name)
        self.shell.config.theme = name
        self.shell.config.save()
        self.shell.app.notify(
            say("theme: {name}", name=option_name("theme", name)), "success"
        )

    def choose_language(self, language: str) -> None:
        """Everything said from now on is in ``language``."""
        config = self.shell.config
        config.language = language
        config.save()
        config.speak()
        self.shell.reworded()
        named = option_name("language", language)
        self.shell.app.notify(say("language: {name}", name=named), "success")

    def set_renderer(self, name: str) -> None:
        if name not in RENDERERS:
            self.shell.app.notify(
                say(
                    "renderer: {now} · choose {all}",
                    now=self.shell.config.renderer,
                    all=" | ".join(RENDERERS),
                ),
                "info",
            )
            return
        self.shell.config.renderer = name
        self.shell.config.save()
        self.shell.set_mode("fullscreen" if name == "fullscreen" else "inline")
        self.shell.app.notify(
            say("renderer: {name} (remembered)", name=option_name("renderer", name)),
            "success",
        )


def _spawning_item() -> dict:
    return {
        "label": say("By generation"),
        "detail": _by_generation(load_settings()),
        "value": "spawning:",
        "group": "spawning",
    }


def _by_generation(limits: SpawnSettings) -> str:
    if isinstance(limits.first, str):
        return say("no limit")
    listed = ", ".join(map(str, limits.by_generation))
    return say("{listed} for each", listed=listed) if limits.ratio == 1 else listed


def _shown(item: dict, changed: str) -> dict:
    """The item as the picker shows it: its group by name, and its value where it has
    options, with what there is to know about a switch. ``changed``: the one it opens on.
    """
    shown = {**item, "group": say(GROUP_NAMES.get(item["group"], item["group"]))}
    shown["current"] = item["value"] == changed
    if options := shown.pop("choices", None):
        [[name, offered]] = options
        value = option_name(name, shown.pop("chosen")[name])
        hint = item["detail"] if len(offered) == 2 else ""
        shown["detail"] = " · ".join(filter(None, (value, hint)))
    return shown


def _logs_item() -> dict:
    return {
        "label": say("Log files"),
        "detail": _kept(log_files.load_settings().keep_days),
        "value": "logs:",
        "group": "logs",
    }


def _kept(days: int) -> str:
    """What becomes of old log files, in words."""
    if days == log_files.KEEP_ALL:
        return say("all are kept")
    return many(
        days,
        "deleted {n} day after their last line",
        "deleted {n} days after their last line",
    )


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
