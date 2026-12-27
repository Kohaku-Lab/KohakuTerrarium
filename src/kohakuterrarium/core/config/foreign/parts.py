"""The parts of a saved config that start a program, load code or connect somewhere."""

import hashlib
import json
import os
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.creature_servers import GONE, is_switch
from kohakuterrarium.core.config.secrets.fields import change_secrets
from kohakuterrarium.core.config.secrets.marks import read_mark
from kohakuterrarium.utils.file.scope import share_of

# Where a part lies in a packed config: keys, and the number of an entry in a list.
At = tuple[str | int, ...]

HIDDEN = "[…]"
_OWN_MODULES = "kohakuterrarium."
# How the loader calls the modules it makes of files.
FROM_A_FILE = "kohaku_custom_"
FOLDER = "folder"
MODEL = "model"
MODEL_OPTIONS = "model_options"
MCP = "mcp_server"
TRIGGER = "trigger"
OPTIONS = "options"
SEARCH = "search"
FILE = "file"
GUARD_OFF = "guard_off"
GUARD_OPTIONS = "guard_options"
ALLOWED = "allowed"
PLACE = "place"

_LISTS = {
    "tools": "tool",
    "subagents": "subagent",
    "triggers": TRIGGER,
    "plugins": "plugin",
}
# What a config says of its model; it goes and comes as one.
MODEL_KEYS = (
    "base_url",
    "api_key_env",
    "model",
    "provider",
    "auth_mode",
    "variation",
    "variation_selections",
)
_PROGRAM = re.compile(
    r"(?:\w+_)?(?:command|cmd|executable|program|binary|exe|bin|cli|argv)(?:_path)?"
)
_ADDRESS = re.compile(
    r"(?:\w+_)?(?:url|urls|endpoint|webhook|host|proxy|address|server)"
)
# What of an MCP server changes neither what it starts nor where it connects.
_HARMLESS = re.compile(
    r"name|enabled|disabled|added_here|shared_id|shared_at|description|transport|\w*timeout\w*"
)


@dataclass(frozen=True)
class Part:
    """One part: ``kind`` and ``name`` for the user, ``runs`` is its exact command,
    module or address. ``form`` is all it is, without secrets, as one text."""

    kind: str
    name: str
    runs: str
    form: str
    place: At = field(default=(), compare=False)
    # The code it loads, a file or a dotted name, and the object in there.
    module: str = field(default="", compare=False)
    called: str = field(default="", compare=False)
    # Whether its options name a program or an address.
    reaches: bool = field(default=False, compare=False)
    # Whether a session that an earlier KT sealed has it without a seal of its own.
    late: bool = field(default=False, compare=False)

    @property
    def fingerprint(self) -> str:
        """What stands for ``form``; only equal parts have the same."""
        return hashlib.sha256(self.form.encode("utf-8", "surrogatepass")).hexdigest()

    def row(self) -> dict[str, str]:
        """The part as it is shown."""
        return {"kind": self.kind, "name": self.name, "runs": self.runs}


def without_secrets(value: Any) -> Any:
    """``value`` with the same text for a secret, whether it is there or a mark is."""

    def masked(_place: Any, text: str, shown: str) -> str:
        marked = read_mark(text)
        return f"{marked[0] if marked else shown}{HIDDEN}"

    def plain(one: Any) -> Any:
        if isinstance(one, Mapping):
            return {str(key): plain(inner) for key, inner in one.items()}
        if isinstance(one, (list, tuple)):
            return [plain(inner) for inner in one]
        if isinstance(one, str) and (marked := read_mark(one)) is not None:
            return f"{marked[0]}{HIDDEN}"
        return one

    return plain(change_secrets(value, masked))


def form_of(*said: Any) -> str:
    """The text that stands for ``said``."""
    return json.dumps(without_secrets(list(said)), sort_keys=True, default=str)


def parts_of(config: Mapping[str, Any]) -> Iterator[Part]:
    """The parts of a packed creature config, also those that are installed."""
    folder = str(config.get("agent_path") or "")
    for key, kind in _LISTS.items():
        for number, entry in enumerate(config.get(key) or ()):
            if isinstance(entry, Mapping):
                name = str(entry.get("name") or entry.get("type") or kind)
                yield from _entry(kind, name, entry, folder, (key, number))
    for number, entry in enumerate(config.get("mcp_servers") or ()):
        if isinstance(entry, Mapping) and not is_switch(entry) and not entry.get(GONE):
            yield server_part(entry, ("mcp_servers", number))
    for key in ("input", "output"):
        entry = config.get(key)
        if isinstance(entry, Mapping):
            own = {k: v for k, v in entry.items() if k != "named_outputs"}
            yield from _entry(key, key, own, folder, (key,))
            for name, named in (entry.get("named_outputs") or {}).items():
                if isinstance(named, Mapping):
                    place = (key, "named_outputs", str(name))
                    yield from _entry(key, str(name), named, folder, place)
    if config.get("base_url") or config.get("api_key_env"):
        said = {key: config.get(key) or "" for key in ("base_url", "api_key_env")}
        shown = without_secrets(said["base_url"]) or said["api_key_env"]
        name = str(config.get("model") or "")
        yield Part(MODEL, name, shown, form_of(MODEL, said), (MODEL,))
    if extra := config.get("extra_body"):
        name = str(config.get("model") or config.get("llm_profile") or "")
        form = form_of(MODEL_OPTIONS, extra)
        shown = json.dumps(without_secrets(extra), ensure_ascii=False, default=str)
        yield Part(MODEL_OPTIONS, name, shown, form, ("extra_body",), late=True)
    # ``memory`` is where an earlier KT had it.
    for key in ("history", "memory"):
        block = config.get(key)
        if isinstance(block, Mapping) and isinstance(block.get("embedding"), Mapping):
            yield from search_part(block["embedding"], (key, "embedding"))
    yield from _shares(config)
    if place := str(config.get("works_at") or ""):
        yield Part(PLACE, "", place, form_of(PLACE, place), ("works_at",))


def server_part(entry: Mapping[str, Any], place: At = ()) -> Part:
    """An MCP server; what it is called does not change what it is."""
    said = {k: v for k, v in entry.items() if v and not _HARMLESS.fullmatch(str(k))}
    shown = without_secrets(said)
    env = [f"{key}={value}" for key, value in (shown.get("env") or {}).items()]
    args = shown.get("args") or []
    command = [
        shown.get("command") or "",
        *(args if isinstance(args, list) else [args]),
    ]
    runs = " ".join(map(str, [*env, *command])) if shown.get("command") else ""
    runs = runs or str(shown.get("url") or "")
    return Part(MCP, str(entry.get("name") or ""), runs, form_of(MCP, said), place)


def search_part(embedding: Mapping[str, Any], place: At = ()) -> Iterator[Part]:
    """What makes the vectors of a search: a service with an address, a named model."""
    said = {key: embedding.get(key) for key in ("base_url", "api_key_env")}
    if any(said.values()):
        shown = without_secrets(said["base_url"] or said["api_key_env"])
        name = str(embedding.get("model") or "")
        yield Part(SEARCH, name, shown, form_of(SEARCH, said), place)
    name, provider = str(embedding.get("model") or ""), embedding.get("provider")
    # Any other loads the model into KT, out of a folder or from the hub.
    if name and provider not in ("api", "none"):
        yield Part(SEARCH, name, "", form_of(SEARCH, name), place, late=True)


def option_parts(row: str, options: Any) -> Iterator[Part]:
    """The programs and addresses in the options a session keeps under ``row``."""
    for name, values in options.items() if isinstance(options, Mapping) else ():
        if runs := _reaching(values):
            form = form_of(OPTIONS, row, str(name), values)
            yield Part(OPTIONS, str(name), ", ".join(runs), form, (str(name),))


def trigger_parts(saved: Any) -> Iterator[Part]:
    """The triggers that a session keeps, which name the class each was made of."""
    for number, one in enumerate(saved if isinstance(saved, list) else ()):
        module = str(one.get("module") or "") if isinstance(one, Mapping) else ""
        # What KT has itself, and what was made of a file, which is not loaded again.
        if module and not module.startswith((_OWN_MODULES, FROM_A_FILE)):
            called = str(one.get("type") or "")
            form = form_of("saved trigger", module, called)
            name = str(one.get("trigger_id") or called)
            runs = f"{module}:{called}"
            yield Part(TRIGGER, name, runs, form, (number,), module, called)


def folder_part(folder: str) -> Part:
    """The folder a creature works in."""
    named = os.path.normcase(os.path.normpath(folder))
    return Part(FOLDER, "", folder, form_of(FOLDER, named))


def recipe_part(source: str) -> Part:
    """The recipe or config, on another computer, that a session was started from."""
    return Part(FILE, "recipe", source, form_of(FILE, source))


def off_part(plugin: str, agent: str) -> Part:
    """That ``agent`` has a plugin off which checks calls."""
    return Part(GUARD_OFF, plugin, "", form_of(GUARD_OFF, plugin, agent))


def wider_part(plugin: str, agent: str, values: Any, shown: str = "") -> Part:
    """That the options ``values`` have such a plugin of ``agent`` let more through.

    Without an ``agent`` it is that of any, as an earlier KT sealed it.
    """
    form = form_of(GUARD_OPTIONS, plugin, *([agent] if agent else []), values)
    return Part(GUARD_OPTIONS, plugin, shown, form)


def allowed_part(tool: str) -> Part:
    """That the user is never asked about ``tool`` in the session."""
    return Part(ALLOWED, tool, "", form_of(ALLOWED, tool))


def granted_part(agent: str, calls: Any) -> Part:
    """That ``calls`` of ``agent`` were allowed, each one once."""
    return Part("granted", agent, "", form_of("granted", agent, calls))


def _entry(
    kind: str, name: str, entry: Mapping[str, Any], folder: str, place: At
) -> Iterator[Part]:
    module, reaching = str(entry.get("module") or ""), _reaching(entry.get("options"))
    if not module and not reaching:
        return
    called = entry.get("class_name") or entry.get("class") or entry.get("config_name")
    called = str(called or "") if module else ""
    of_type = entry.get("type") or ("package" if kind == "plugin" else "custom")
    if module and of_type != "package" and not module.startswith(_OWN_MODULES):
        module = file_of(module, folder)
    code = f"{module}:{called}" if called else module
    runs = ", ".join([*filter(None, [code]), *reaching])
    form = form_of(kind, entry, code)
    yield Part(kind, name, runs, form, place, module, called, bool(reaching))


def file_of(module: str, folder: str) -> str:
    """The file that a ``custom`` part of a creature in ``folder`` names."""
    if module.startswith("@"):
        return module
    path = Path(module)
    whole = path if path.is_absolute() or not folder else Path(folder) / path
    return os.path.normpath(whole)


def _reaching(options: Any) -> list[str]:
    """The programs and addresses among ``options``, however deep."""
    found: list[str] = []

    def look(value: Any) -> None:
        for key, one in value.items():
            name = str(key).lower()
            if isinstance(one, Mapping):
                look(one)
            elif isinstance(one, (list, tuple)) and any(
                isinstance(inner, Mapping) for inner in one
            ):
                for inner in one:
                    if isinstance(inner, Mapping):
                        look(inner)
            elif (
                one
                and isinstance(one, (str, list, tuple))
                and (_PROGRAM.fullmatch(name) or _ADDRESS.fullmatch(name))
            ):
                said = one if isinstance(one, str) else " ".join(map(str, one))
                found.append(f"{key}: {said}")

    if isinstance(options, Mapping):
        look(without_secrets(options))
    return found


def _shares(config: Mapping[str, Any]) -> Iterator[Part]:
    """The files on other computers; to read one signs in there."""
    for key in ("agent_path", "system_prompt_file"):
        if share_of(str(config.get(key) or "")):
            yield Part(FILE, key, str(config[key]), form_of(FILE, config[key]), (key,))
    for key in ("prompt_context_files", "skills"):
        value = config.get(key)
        files = value.values() if isinstance(value, Mapping) else value or ()
        shared = [str(one) for one in files if share_of(str(one))]
        if shared:
            yield Part(FILE, key, ", ".join(shared), form_of(FILE, value), (key,))


# That the seals of the session are those of a KT that knows the late parts.
WITH_LATE = Part("with_late", "", "", form_of("with late parts"))

# That the session began here, or that all of it was allowed.
HERE = Part("here", "", "", form_of("here"))

__all__ = [
    "ALLOWED",
    "FOLDER",
    "FROM_A_FILE",
    "GUARD_OFF",
    "GUARD_OPTIONS",
    "HERE",
    "MCP",
    "MODEL",
    "MODEL_KEYS",
    "MODEL_OPTIONS",
    "OPTIONS",
    "PLACE",
    "Part",
    "SEARCH",
    "TRIGGER",
    "WITH_LATE",
    "allowed_part",
    "folder_part",
    "form_of",
    "granted_part",
    "off_part",
    "option_parts",
    "parts_of",
    "recipe_part",
    "search_part",
    "server_part",
    "trigger_parts",
    "wider_part",
    "without_secrets",
]
