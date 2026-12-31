"""ktui's and KT's settings: what they are now, and setting them. The Settings page shows them;
inline, ``/config`` (``/settings``) lists them in one categorised picker.

The list is docked at the input with a section column:

    display    layout, colours, tool-call detail: enter switches, or lists the options (remembered)
    models     the session's model (opens /model), the default and the one for compaction
    behaviour  whether creatures ask first, how many may live below one, summaries, pictures
    providers  their keys and sign-ins: enter lists what can be done; "+ add a provider"
    your models  presets: default, edit, delete; "+ add a model"
    mcp        MCP servers: edit, delete; "+ add an MCP server"
    KT itself  setup, the process of the creatures, what opens sounds and videos, log files, the
                rest on the page

Everything persists through the same functions as ``kt config`` and the web settings page
(``config_edit.py`` holds the editors, ``sign_in.py`` asks for credentials, ``kept.py``
keeps what holds for the whole KT).
"""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.terminal.ktui.around.looks import TALL
from kohakuterrarium.terminal.ktui.settings.remembered import (
    LANGUAGES,
    LINKS,
    RENDERERS,
    VERBOSITY,
)
from kohakuterrarium.terminal.ktui.settings.edit import (
    ADD_PROVIDER,
    mcp_rows,
    model_rows,
)
from kohakuterrarium.terminal.ktui.settings.converter import used_words
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.frame.look import CHOICES, paint
from kohakuterrarium.terminal.ktui.settings.kept import (
    ASKING,
    ATTENTION,
    DRAWING,
    IDLE,
    DOWNLOADS,
    LOGS,
    MEDIA,
    PICTURES,
    PROCESS,
    SPAWNING,
    SUMMARIES,
)
from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, Place
from kohakuterrarium.terminal.ktui.models.items import model_id
from kohakuterrarium.terminal.ktui.models.picker import ModelPicker
from kohakuterrarium.terminal.ktui.models.pictures import default_words
from kohakuterrarium.terminal.ktui.models.sources import LocalModels, source_for
from kohakuterrarium.terminal.ktui.pages.graph import attention
from kohakuterrarium.terminal.ktui.pages.graph import growth
from kohakuterrarium.terminal.ktui.pages.settings.options import parse
from kohakuterrarium.terminal.ktui.pages.settings.rows import option_name
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import many, reason_of, say
from kohakuterrarium.core.config.types import UNLIMITED
from kohakuterrarium.studio.identity.node_settings import SAME, SEPARATE
from kohakuterrarium.llm.profiles.api_keys import NO_KEY
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.studio.identity.codex.oauth import get_status
from kohakuterrarium.studio.identity.llm.default import (
    choose_compact_model,
    resolve_and_set_default,
)
from kohakuterrarium.studio.identity.api_keys import get_existing_key
from kohakuterrarium.studio.identity.llm.backends import list_backends
from kohakuterrarium.studio.identity.session_summary import LLM, OFF, SOURCES
from kohakuterrarium.terrarium.spawn.settings import SpawnSettings
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# groups whose heading is not their name
GROUP_NAMES = {"mcp": "MCP servers"}
# who writes the summary of a session
WRITERS = {
    "llm": "the model",
    "compaction": "the last compaction",
    "heuristic": "the first message",
    "off": "off",
}
# how the setting reads while no model for compaction is chosen
OWN = "the creature's own model"
# the setting that is about one creature among those of the models
SESSION_MODEL = "model:session"
# what else is about the whole KT: its command, its name, what it is
AROUND = (
    ("usage", "Usage", "all sessions, and what is left of subscriptions"),
    ("space", "Disk space used", "by saved sessions; files that may go"),
    ("machines", "Machines", "other computers whose creatures work with those here"),
    ("gems", "Gems", "your assistants, which also look in by themselves"),
    (
        "invite",
        "Claude Code, Codex, agy …",
        "in this team, in this session, or managing KT",
    ),
)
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
                "behaviour",
                "providers",
                "your models",
                "mcp",
                "KT itself",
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
            case "behaviour":
                return self._behaviour_items()
            case "KT itself":
                return self._kt_items()
            case "providers":
                return self._provider_items()
        rows = {"your models": model_rows, "mcp": mcp_rows}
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
                say("high lists every call open, without batching"),
            ),
            _choice(
                say("Links"),
                "links",
                LINKS,
                config.links,
                say("osc8 clickable · text writes name (url) · applies on next start"),
            ),
        ]
        items.append(
            _choice(
                say("Pictures of creatures"),
                "pictures",
                ["on", "off"],
                "on" if config.pictures else "off",
                say(
                    "on the page Graph, in a terminal of {rows} rows or more", rows=TALL
                ),
            )
        )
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
        items = [
            {
                "label": say("Session model"),
                "detail": self.shell.models.called(entry.view.usage.model) or "?",
                "value": SESSION_MODEL,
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
        if told := self.shell.kept.now(DRAWING):
            items.append(
                {
                    "label": say("Default model for pictures"),
                    "detail": default_words(told),
                    "value": "model:pictures",
                    # the name it has on the web page, and the earlier one
                    "words": f"{say('Model for pictures')} {say('Model for images')}",
                    "group": "models",
                }
            )
        items.append(
            {
                "label": say("Voice input"),
                "detail": say("in the message box of the web page and the app"),
                "value": "voice:",
                "words": say("microphone speak read aloud"),
                "group": "models",
            }
        )
        if told := self.shell.kept.now(IDLE):
            idle = _item(say("Compact while idle"), _idle(told["tokens"]), "idle:")
            items.append({**idle, "group": "models"})
        return items

    def _behaviour_items(self) -> list[dict]:
        kept, items = self.shell.kept, []
        if told := kept.now(ASKING):
            hint = say("before they run a command or change something")
            items.append(
                _switch(say("Ask before changes"), "asking", told["ask"], hint)
            )
        if told := kept.now(SPAWNING):
            limits = say("below each: {limits}", limits=_by_generation(told))
            items.append(_item(say("Spawned creatures"), limits, "spawning:"))
        if told := kept.now(ATTENTION):
            reads = attention.in_words(told)
            items.append(_item(say("Channel messages"), reads, "attention:"))
        if told := kept.now(SUMMARIES):
            items.append(
                _item(say("Session summaries"), _summaries(told), "summaries:")
            )
        if told := kept.now(PICTURES):
            most = say("the newest {n} go to a Codex model", n=told["count"])
            items.append(_item(say("Pictures"), most, "pictures:"))
        return [{**item, "group": "behaviour"} for item in items]

    def _kt_items(self) -> list[dict]:
        kept = self.shell.kept
        items = [
            _item(say("Setup"), say("add a provider, take the tutorial"), "setup:"),
            _item(
                say("Show me how it works"),
                say("how the Work page, the Graph page or ctrl+k works, by doing it"),
                "lesson:",
            ),
        ]
        told = kept.now(PROCESS)
        if told.get("can_separate"):
            forced = told["from_environment"]
            hint = (
                say("KT_NODE_PROCESS={value} overrides this", value=forced)
                if forced
                else say(
                    "a crash does not take the page down with it · from the next start"
                )
            )
            separate = told["process"] == SEPARATE
            label = say("Creatures in a process of their own")
            items.append(_switch(label, "process", separate, hint))
        if told := kept.now(MEDIA):
            opens = say("Sounds and videos of every kind")
            items.append(_item(opens, used_words(told), "converter:"))
        if told := kept.now(LOGS):
            items.append(_item(say("Log files"), _kept(told["keep_days"]), "logs:"))
        if told := kept.now(DOWNLOADS):
            detail = say(_DOWNLOADS[told["kind"]])
            items.append(_item(say("Download sources"), detail, "downloads:"))
        items += [
            _item(say(label), say(about), f"around:{command}")
            for command, label, about in AROUND
        ]
        there = say("accounts, phone and remote, screens, updates, security check")
        items.append(_item(say("More on the page"), there, "page:"))
        return [{**item, "group": "KT itself"} for item in items]

    def _provider_items(self) -> list[dict]:
        """The providers, those that can be used first."""
        items = []
        for row in list_backends():
            name, known = row["name"], bool(row["available"])
            if row["backend_type"] == "grok-subscription":
                state = say("signed in") if known else say("has its own sign-in")
            elif row["backend_type"] == "codex" and not row["base_url"]:
                known = bool(get_status()["authenticated"])
                state = say("signed in") if known else say("not signed in")
            else:
                key = get_existing_key(name)
                state = mask(key) if key or not known else say("needs no key")
                known = known or bool(key)
            where = row["base_url"] if known else row["api_key_env"]
            detail = " · ".join(filter(None, (state, where)))
            item = _item(name, detail, f"cfg:provider:{name}")
            items.append({**item, "known": known})
        items.sort(key=lambda item: (not item["known"], item["label"]))
        add = _item(say("+ add a provider"), "", ADD_PROVIDER)
        items.append({**add, "tone": "info"})
        return [{**item, "group": "providers"} for item in items]

    async def open(self, group: str | None = None, at: str = "") -> None:
        """``/config``: every setting in one list, opened on ``group`` or on the setting
        ``at``. After a display setting or a switch changed the list is back, on that setting.
        """
        shell = self.shell
        await shell.kept.load()
        while True:
            items = {item["value"]: item for item in self.items()}
            spec = Picker(
                items=[shown_item(item, at) for item in items.values()],
                title=say("Settings"),
                placeholder=say("type to filter settings"),
                sidebar=True,
                section=(
                    say(GROUP_NAMES.get(group, group)) if group and not at else None
                ),
                max_visible=10,
            )
            value = str(await shell.panel(spec) or "")
            kind, _, name = value.partition(":")
            if kind == "switch":
                await self.act(value)
            elif kind != "set":
                break
            elif option := await self._option(items[value]):
                await self.apply(name, option)
                if name == "renderer":
                    return
            at, group = value, None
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
            case "model" if rest == "pictures":
                await self.shell.draws.open_default()
            case "model":
                await self._default_model()
            case "switch":
                await self.switch(rest)
            case "spawning":
                await self.set_spawning()
            case "attention":
                await self.set_attention()
            case "summaries":
                await self.set_summaries()
            case "pictures":
                await self.set_pictures()
            case "logs":
                await self.set_logs()
            case "downloads":
                await self.set_downloads()
            case "idle":
                await self.set_idle()
            case "voice":
                shell.app.notify(
                    say(
                        "A terminal has no microphone: speak in the message box of the "
                        "web page or the app. The model: kt config voice"
                    ),
                    "info",
                )
            case "left":
                await shell.gone.read(rest)
            case "converter":
                await shell.converter.settle()
            case "setup":
                await shell.setup.open()
            case "lesson":
                await shell.teaching.open(rest)
            case "around":
                await shell.command(f"/{rest}")
            case "page":
                await self.open_page(rest)

    async def switch(self, name: str) -> None:
        """The other state of a setting that is on or off."""
        kept, notify = self.shell.kept, self.shell.app.notify
        if name == "asking":
            ask = not kept.now(ASKING)["ask"]
            await kept.save(ASKING, {"ask": ask})
            self.shell.asks.forget()
            await self.shell.asks.load(self.shell.focused)
            said = (
                say("creatures ask before they change something, in new sessions")
                if ask
                else say("creatures no longer ask before they change something")
            )
        else:
            separate = kept.now(PROCESS)["process"] != SEPARATE
            await kept.save(PROCESS, {"process": SEPARATE if separate else SAME})
            said = say("applies from the next start of KT")
        notify(said, "success")

    def show_asking(self) -> None:
        """Opens the settings on whether creatures ask before changes."""
        shell, at = self.shell, "switch:asking"
        if shell.mode == "fullscreen":
            place = Place(page="settings", area=DETAIL, item=f"behaviour/{at}")
            shell.chrome.go(place)
        else:
            shell.spawn(self.open("behaviour", at))

    async def open_page(self, section: str = "") -> None:
        """The settings of the web page."""
        # a link names only sections of KT itself, not those of packages
        place = f"settings/{section}" if section and ":" not in section else "settings"
        await self.shell.kt.open_page(place)

    async def set_spawning(self) -> None:
        """How many creatures may live below one."""
        told = self.shell.kept.now(SPAWNING)
        first = None if told["first"] == UNLIMITED else told["first"]
        fields = growth.line_fields(first, told["ratio"], say(EACH_FIRST))
        values = await self.shell.forms.ask(say("Spawned creatures"), fields)
        limits = growth.changed(fields, values) if values else {}
        if limits:
            now = await self.shell.kept.save(SPAWNING, limits)
            said = say("below each: {limits}", limits=_by_generation(now))
            self.shell.app.notify(said, "success")

    async def set_attention(self) -> None:
        """Who reads a channel message at once, and when the others do."""
        fields = attention.fields(self.shell.kept.now(ATTENTION), None)
        values = await self.shell.forms.ask(say("Channel messages"), fields)
        if values and (new := attention.changed(fields, values)):
            now = await self.shell.kept.save(ATTENTION, new)
            said = say("read at once by {words}", words=attention.in_words(now))
            self.shell.app.notify(said, "success")

    async def set_summaries(self) -> None:
        """Who writes the one-line summaries of the sessions, how often, with which model."""
        told = self.shell.kept.now(SUMMARIES)
        fields = [
            {
                "name": "source",
                "label": say("Written by"),
                "control": "select",
                "options": [{"label": say(WRITERS[s]), "value": s} for s in SOURCES],
                "value": told["source"],
            },
            {
                "name": "every_n_turns",
                "label": say("Again after"),
                "value": str(told["every_n_turns"]),
                "hint": say("turns"),
                "when": lambda values: values["source"] != OFF,
            },
            {
                "name": "model",
                "label": say("Model"),
                "value": told["model"],
                "hint": say("provider/model; empty: the session's own"),
                "when": lambda values: values["source"] == LLM,
            },
        ]
        numbers = {"every_n_turns": {"type": "int", "min": 1, "max": 100}}
        now = await self._ask(say("Session summaries"), fields, SUMMARIES, numbers)
        if now:
            said = say("session summaries: {how}", how=_summaries(now))
            self.shell.app.notify(said, "success")

    async def set_pictures(self) -> None:
        """How many pictures of a conversation a Codex model gets with each request."""
        field = {
            "name": "count",
            "label": say("Pictures"),
            "value": str(self.shell.kept.now(PICTURES)["count"]),
            "hint": say("the newest ones of a conversation, with each request"),
        }
        numbers = {"count": {"type": "int", "min": 1}}
        now = await self._ask(say("Pictures"), [field], PICTURES, numbers)
        if now:
            said = say("the newest {n} go to a Codex model", n=now["count"])
            self.shell.app.notify(said, "success")

    async def set_logs(self) -> None:
        """How long log files are kept."""
        field = {
            "name": "keep_days",
            "label": say("Days"),
            "value": str(self.shell.kept.now(LOGS)["keep_days"]),
            "hint": say("days after its last line; 0 keeps all"),
        }
        numbers = {"keep_days": {"type": "int", "min": 0}}
        now = await self._ask(say("Log files"), [field], LOGS, numbers)
        if now:
            said = say("log files: {kept}", kept=_kept(now["keep_days"]))
            self.shell.app.notify(said, "success")

    async def set_downloads(self) -> None:
        """Where KT downloads from; addresses of one's own are set on the page or with
        ``kt config downloads``."""
        now = self.shell.kept.now(DOWNLOADS)["kind"]
        rows = [
            {"label": say(said), "value": kind, "current": kind == now}
            for kind, said in _DOWNLOADS.items()
        ]
        picker = Picker(
            items=rows, title=say("Download sources"), placeholder=" ", esc=say("back")
        )
        if kind := await self.shell.panel(picker):
            await self.shell.kept.save(DOWNLOADS, {"kind": str(kind)})
            self.shell.app.notify(say(_DOWNLOADS[str(kind)]), "success")

    async def set_idle(self) -> None:
        """Whether idle conversations are compacted before the cache of their model runs
        out, and from how many tokens on."""
        told = self.shell.kept.now(IDLE)
        field = {
            "name": "tokens",
            "label": say("From tokens"),
            "value": str(told["tokens"] or told["default"]),
            "hint": say(
                "0 turns it off · only where that is cheaper and the provider says how "
                "long its cache lasts"
            ),
        }
        numbers = {"tokens": {"type": "int", "min": 0}}
        now = await self._ask(say("Compact while idle"), [field], IDLE, numbers)
        if now:
            said = say("compact while idle: {idle}", idle=_idle(now["tokens"]))
            self.shell.app.notify(said, "success")

    async def _ask(
        self, title: str, fields: list[dict], name: str, numbers: dict[str, dict]
    ) -> dict | None:
        """A form for a group of what KT keeps; the group as saved, None when cancelled.
        ``numbers``: the fields that take one, and its bounds."""
        saved: dict = {}

        async def save(values: dict[str, str]) -> dict[str, str]:
            given: dict[str, Any] = {k: v.strip() for k, v in values.items()}
            for key, spec in numbers.items():
                if key not in given:
                    continue
                try:
                    given[key] = parse({**spec, "default": None}, given[key])
                except ValueError as exc:
                    return {key: str(exc)}
                if given[key] is None:
                    return {key: say("needs a value")}
            try:
                saved.update(await self.shell.kept.save(name, given))
            except (OSError, RemoteError) as exc:
                return {fields[0]["name"]: one_line(reason_of(exc), 300)}
            return {}

        if await self.shell.forms.ask(title, fields, save) is None:
            return None
        return saved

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
                for entry in shell.entries.values():
                    entry.view.show_calls(**shell.config.calls)
                shell.app.notify(
                    say(
                        "tool calls: {option} · from the next one on",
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
            case "pictures":
                shell.config.pictures = option == "on"
                shell.config.save()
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
        shell.draws.forget()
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


def _by_generation(told: dict) -> str:
    limits = SpawnSettings(first=told["first"], ratio=told["ratio"])
    if isinstance(limits.first, str):
        return say("no limit")
    listed = ", ".join(map(str, limits.by_generation))
    return say("{listed} for each", listed=listed) if limits.ratio == 1 else listed


def _summaries(told: dict) -> str:
    """Who writes the summaries, and how often."""
    if forced := told.get("source_override"):
        return say("KT_SESSION_SUMMARY_SOURCE={value} overrides this", value=forced)
    if told["source"] == OFF:
        return say(OFF)
    writer = say("by {writer}", writer=say(WRITERS[told["source"]]))
    again = many(told["every_n_turns"], "after each turn", "again after {n} turns")
    model = told["model"] if told["source"] == LLM else ""
    return " · ".join(filter(None, (writer, model, again)))


def shown_item(item: dict, at: str = "") -> dict:
    """The item as the picker shows it: its group by name, and its value where it has
    options, with what there is to know about a switch. ``at``: the one the list opens on.
    """
    shown = {**item, "group": say(GROUP_NAMES.get(item["group"], item["group"]))}
    shown["current"] = item["value"] == at
    if options := shown.pop("choices", None):
        [[name, offered]] = options
        value = option_name(name, shown.pop("chosen")[name])
        hint = item["detail"] if len(offered) == 2 else ""
        shown["detail"] = " · ".join(filter(None, (value, hint)))
    if "on" in shown:
        state = say("on") if shown.pop("on") else say("off")
        shown["detail"] = " · ".join(filter(None, (state, item["detail"])))
    return shown


def _idle(tokens: int) -> str:
    """From where on idle conversations are compacted, in words."""
    return say("from {tokens} tokens on", tokens=f"{tokens:,}") if tokens else say(OFF)


_DOWNLOADS = {
    "automatic": "official places, a faster mirror when one fails or crawls",
    "official": "official places only",
    "china": "mirrors in mainland China first",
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


def _item(label: str, detail: str, value: str) -> dict:
    return {"label": label, "detail": detail or None, "value": value}


def _switch(label: str, name: str, on: bool, detail: str) -> dict:
    return {**_item(label, detail, f"switch:{name}"), "on": on}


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
