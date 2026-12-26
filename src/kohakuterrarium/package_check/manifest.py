"""What is wrong with a ``kohaku.yaml`` and with the parts it lists."""

import re
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet

from kohakuterrarium.bootstrap.io import AN_INPUT, AN_OUTPUT
from kohakuterrarium.bootstrap.plugins import A_PLUGIN
from kohakuterrarium.bootstrap.tools import A_TOOL
from kohakuterrarium.bootstrap.triggers import A_TRIGGER
from kohakuterrarium.bootstrap.unknown import misnamed_hooks, unfinished_entry
from kohakuterrarium.commands.base import BaseCommand
from kohakuterrarium.core.loader import (
    ModuleLoader,
    ModuleLoadError,
    OptionsError,
    Part,
)
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.profiles.backend_registry import (
    PackageBackendDescriptor,
    load_backend_class,
    load_creature_class,
)
from kohakuterrarium.llm.voice.service import VoiceService
from kohakuterrarium.modules.chat_app.base import ChatApp
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, not_a_tool
from kohakuterrarium.modules.user_command.base import BaseUserCommand
from kohakuterrarium.package_check.fault import Faults
from kohakuterrarium.package_check.places import Lines, place_in_code
from kohakuterrarium.package_check.words import WordsCheck
from kohakuterrarium.packages.installed.needed import notes_on_use, without_comments
from kohakuterrarium.packages.manifest import manifest_notes
from kohakuterrarium.packages.marketplace.marketplace import untried_note
from kohakuterrarium.packages.resolve import ensure_package_importable
from kohakuterrarium.packages.slots.ui import parse_ui_slot
from kohakuterrarium.packages.walk import manifest_entry_rel_path
from kohakuterrarium.packages.words import LISTED
from kohakuterrarium.skills.discovery import load_skill_from_path, skill_file
from kohakuterrarium.stickers.pack import read_pack
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
    resolve_registration,
)
from kohakuterrarium.utils.wording.config_values import A_LIST, A_MAPPING, wrong_kind

# What an entry's class has to be: the first that fits. None fits: the last says so.
_PARTS: dict[str, tuple[Part, ...]] = {
    "tools": (A_TOOL,),
    "plugins": (A_PLUGIN,),
    "triggers": (A_TRIGGER,),
    "io": (
        AN_INPUT,
        AN_OUTPUT,
        Part("input or output", (BaseInputModule, BaseOutputModule)),
    ),
    "commands": (Part("command", BaseCommand, ("execute",)),),
    "user_commands": (Part("slash command", BaseUserCommand, ("execute",)),),
}
_CHAT_APP = Part("chat app", ChatApp)
_VOICE_SERVICE = Part("voice service", VoiceService)
FOLDERS = {
    "creatures": ("config.yaml", "config.yml", "config.json", "config.toml"),
    "terrariums": ("terrarium.yaml", "terrarium.yml"),
}
_BEGINS_WITH_FILE = re.compile(r"(\S+\.ya?ml) ")


class ManifestCheck:
    """Goes through the manifest of the package ``name`` in ``root``."""

    def __init__(self, name: str, root: Path, record: dict, faults: Faults) -> None:
        self.name, self.root, self.record, self.faults = name, root, record, faults
        self.file = next(
            file
            for file in (root / "kohaku.yaml", root / "kohaku.yml")
            if file.exists()
        )
        self.lines = Lines(self.file)
        self.loader = ModuleLoader(root)
        # The options of each tool and plugin whose code could be read.
        self.options: dict[tuple[str, str], dict[str, Any]] = {}
        ensure_package_importable(name)

    def tell(self, text: str, *steps: str | int, minor: bool = False) -> None:
        """Note ``text`` about what stands below ``steps`` in the manifest."""
        line = self.lines.at(*steps) if steps else self.lines.of(text) or 1
        self.faults.add(self.file, line, text, minor=minor)

    def run(self, manifest: dict[str, Any]) -> None:
        """Check the package itself, then each part it lists."""
        self._about(manifest)
        checks: dict[str, Callable[..., None]] = {
            **dict.fromkeys(_PARTS, self._module),
            **dict.fromkeys(FOLDERS, self._folder),
            **dict.fromkeys(("prompts", "templates"), self._text),
            "subagents": self._subagent,
            "skills": self._skill,
            "stickers": self._stickers,
            "chat_apps": partial(self._class_of, _CHAT_APP),
            "voice_services": partial(self._class_of, _VOICE_SERVICE),
            "llm_backends": self._backend,
            "drive_registrations": self._registration,
        }
        for kind, check in checks.items():
            entries = manifest.get(kind) or []
            if not isinstance(entries, list):
                self.tell(wrong_kind(kind, entries, A_LIST), kind)
                continue
            for i, entry in enumerate(entries):
                if isinstance(entry, str) and kind in FOLDERS:
                    entry = {"name": entry}
                if not isinstance(entry, dict):
                    wrong = wrong_kind(f"{kind}[{i}]", entry, A_MAPPING)
                    self.tell(wrong, kind, i)
                elif not isinstance(entry.get("name"), str) or not entry["name"]:
                    self.tell(f"`{kind}[{i}]` has no `name`", kind, i)
                else:
                    self._one(check, kind, i, entry)
        if (slot := parse_ui_slot(self.record)) is not None and slot.error:
            self.tell(f"`ui`: {slot.error}", "ui")
        self._words(manifest)

    def _words(self, manifest: dict[str, Any]) -> None:
        """What the package says of its modules in other languages."""
        words = WordsCheck(self.root, self.faults)
        for module_type, kind in LISTED.items():
            entries = manifest.get(kind)
            for entry in entries if isinstance(entries, list) else ():
                name = entry.get("name") if isinstance(entry, dict) else None
                if not name or self._is_other(module_type, name):
                    continue
                known = {} if kind == "subagents" else None
                options = self.options.get((module_type, name), known)
                words.module(module_type, name, options)
        words.run()

    def _is_other(self, module_type: str, name: str) -> bool:
        """Whether a tool is known to be one of the other kind of tools."""
        other = {"tool": "native_tool", "native_tool": "tool"}.get(module_type)
        return (other, name) in self.options

    def _one(self, check: Callable[..., None], kind: str, i: int, entry: dict) -> None:
        """Check one entry; what its code raises is told where that happened."""
        try:
            check(kind, i, entry)
        except (KTError, ModuleLoadError) as error:
            self._failed(error, kind, i)
        except Exception as error:
            # Its constructor may need what only the computer it runs on has.
            text = f"{entry['name']}: {type(error).__name__}: {error}"
            self._failed(error, kind, i, text=text, minor=True)

    def _failed(
        self,
        error: Exception,
        kind: str,
        i: int,
        *,
        text: str = "",
        minor: bool = False,
    ) -> None:
        text = text or str(error)
        if place := place_in_code(error, self.root):
            self.faults.add(*place, text, minor=minor)
            return
        quoted = re.findall(r"['`]([^'`]+)['`]", text)
        entry = self.record[kind][i]
        for key in ("class", "class_name", "config", "module"):
            value = f"{entry.get(key)}." if isinstance(entry, dict) else ""
            if any(value.startswith(f"{one}.") for one in quoted):
                self.tell(text, kind, i, key, minor=minor)
                return
        self.tell(text, kind, i, minor=minor)

    def _about(self, manifest: dict[str, Any]) -> None:
        """What the package says about itself."""
        for key in ("name", "version"):
            if not manifest.get(key):
                self.tell(f"kohaku.yaml has no `{key}`", minor=True)
        if constraint := str(manifest.get("framework") or ""):
            try:
                SpecifierSet(constraint)
            except InvalidSpecifier:
                self.tell(
                    f"`framework` is not a range of versions: {constraint}; write for "
                    "example `>=3.0,<4.0`",
                    "framework",
                )
            else:
                version = str(manifest.get("version") or "it")
                if note := untried_note(self.name, version, constraint):
                    self.tell(note, "framework", minor=True)
        libraries = manifest.get("python_dependencies") or []
        if not isinstance(libraries, list):
            wrong = wrong_kind("python_dependencies", libraries, A_LIST)
            self.tell(wrong, "python_dependencies")
            libraries = []
        for i, library in enumerate(libraries):
            try:
                Requirement(str(library))
            except InvalidRequirement:
                self.tell(
                    f"`python_dependencies[{i}]` is not what pip installs: {library}",
                    *("python_dependencies", i),
                )
        for note in manifest_notes(self.root):
            self.tell(note, minor=True)
        for note in notes_on_use(self.root, manifest, self.name):
            self._about_config(note)

    def _about_config(self, note: str) -> None:
        """Tell a ``note`` that begins with a config of the package at its line."""
        begins = _BEGINS_WITH_FILE.match(note)
        file = self.root / begins[1] if begins else self.file
        other = re.search(r"the package ([\w.-]+),", note)
        text = file.read_text(encoding="utf-8", errors="replace")
        wanted = f"@{other[1]}/" if other else ""
        lines = without_comments(text).splitlines()
        line = next((n for n, one in enumerate(lines, 1) if wanted in one), 1)
        self.faults.add(file, line, note, minor=True)

    # one entry of each kind

    def _module(self, kind: str, i: int, entry: dict) -> None:
        parts = _PARTS[kind]
        if unfinished := unfinished_entry(self.name, parts[-1].kind, entry):
            self.tell(unfinished, kind, i)
            return
        module, name = entry["module"], entry.get("class") or entry["class_name"]
        found = self.loader.load_class(module, name, "package")
        part = next((one for one in parts if one.fits(found)), parts[-1])
        try:
            made = self.loader.load_instance(module, name, "package", part=part)
        except OptionsError:
            self._note_options(entry["name"], found)
            return  # A creature that uses it gives them.
        if isinstance(made, BaseTool) and (why := not_a_tool(made)):
            raise ModuleLoadError(why)
        self._note_options(entry["name"], made)
        for note in misnamed_hooks(made) if isinstance(made, BasePlugin) else ():
            self.tell(note, kind, i, minor=True)

    def _note_options(self, name: str, part: Any) -> None:
        """Remember which options ``part``, a tool or a plugin or its class, declares."""
        if getattr(part, "is_provider_native", False):
            module_type, declared = "native_tool", "provider_native_option_schema"
        elif hasattr(part, "runtime_option_schema"):
            module_type, declared = "tool", "runtime_option_schema"
        else:
            module_type, declared = "plugin", "option_schema"
        try:
            schema = getattr(part, declared)()
        except Exception:
            return  # Not known: a class alone may not be able to say it.
        self.options[(module_type, name)] = schema or {}

    def _class_of(self, part: Part, kind: str, i: int, entry: dict) -> None:
        if unfinished := unfinished_entry(self.name, part.kind, entry):
            self.tell(unfinished, kind, i)
            return
        name = entry.get("class") or entry["class_name"]
        if not part.fits(self.loader.load_class(entry["module"], name, "package")):
            place = self.loader.module_file(entry["module"], "package")
            raise part.no_fit(name, place or entry["module"])

    def _subagent(self, kind: str, i: int, entry: dict) -> None:
        if not entry.get("module"):
            unfinished = {"name": entry["name"], "class": "-"}
            self.tell(unfinished_entry(self.name, "sub-agent", unfinished), kind, i)
            return
        self.loader.load_config_object(
            entry["module"],
            entry.get("config"),
            "package",
            kind=SubAgentConfig,
            named=entry["name"],
        )

    def _backend(self, _kind: str, _i: int, entry: dict) -> None:
        backend = PackageBackendDescriptor.from_manifest(self.name, entry)
        if backend.class_name:
            load_backend_class(backend.name)
        if backend.is_bound:
            load_creature_class(backend.name)

    def _registration(self, _kind: str, _i: int, entry: dict) -> None:
        resolve_registration(
            DriveRegistrationDescriptor.from_manifest(self.name, entry)
        )

    def _folder(self, kind: str, i: int, entry: dict) -> None:
        path = manifest_entry_rel_path(entry, kind) or ""
        if not any((self.root / path / name).is_file() for name in FOLDERS[kind]):
            self.tell(f"{path} has no {FOLDERS[kind][0]}", kind, i)

    def _path(self, kind: str, i: int, entry: dict) -> Path | None:
        """Where the ``path`` of an entry leads; None, and a fault, without one."""
        if isinstance(entry.get("path"), str) and entry["path"]:
            return self.root / entry["path"]
        self.tell(f"`{kind}[{i}]` has no `path`", kind, i)
        return None

    def _text(self, kind: str, i: int, entry: dict) -> None:
        path = self._path(kind, i, entry)
        if path is not None and not path.is_file():
            self.tell(f"This file is not there: {entry['path']}", kind, i, "path")

    def _skill(self, kind: str, i: int, entry: dict) -> None:
        if (path := self._path(kind, i, entry)) is None:
            return
        file = skill_file(path)
        if file is None:
            self.tell(f"{entry['path']} has no SKILL.md", kind, i, "path")
            return
        skill = load_skill_from_path(file, origin="package", default_name=entry["name"])
        if skill is None:
            self.faults.add(file, 1, "The skill cannot be read")
        elif not (skill.description or entry.get("description")):
            text = "The skill has no `description`, so no creature knows when to use it"
            self.faults.add(file, 1, text, minor=True)

    def _stickers(self, kind: str, i: int, entry: dict) -> None:
        path = self._path(kind, i, entry)
        if path is not None and read_pack(path, entry["name"]) is None:
            self.tell(f"{entry['path']} holds no sticker pack", kind, i, "path")


__all__ = ["FOLDERS", "ManifestCheck"]
