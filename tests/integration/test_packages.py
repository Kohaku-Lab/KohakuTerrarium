"""Integration test for the ``packages/`` package.

This is the comprehensive USAGE EXAMPLE of the kt package system. Each
method runs a COMPLETE workflow end-to-end — never a granular
per-method check. The only seam is the packages directory: it is
redirected to a per-test ``tmp_path`` by monkeypatching
``packages.locations.PACKAGES_DIR`` (the documented test hook —
``_packages_dir()`` consults it live). Everything else is a production
collaborator: real bundle directories written to ``tmp_path`` as the
install source, the real ``install_package`` copytree / ``.link``
writer, the real ``kohaku.yaml`` manifest loader, the real
``list_packages`` enumerator, and the real ``resolve_package_path``
``@pkg/path`` resolver.

The workflows mirror how the codebase actually drives ``packages/``:

- ``cli/packages.py`` → ``studio/catalog/packages/packages.py`` runs the
  ``kt install`` / ``kt list`` / ``kt info`` / ``kt uninstall``
  lifecycle: ``install_package_op`` → ``list_installed_packages`` →
  ``load_agent_info`` / ``get_package_modules`` → ``uninstall_package_op``.
- ``core/config/load.py`` (``_resolve_base_config``) and
  ``terrarium/tools/lifecycle.py`` resolve ``@pkg/creatures/<name>``
  references in recipes via ``is_package_ref`` + ``resolve_package_path``.
- ``packages/resolve.py`` scanners (``resolve_package_tool`` etc.) are
  what ``bootstrap`` uses to find package-declared tools / io / triggers.

So the tests drive install → list → info → resolve → re-install →
uninstall the SAME way a real ``kt install`` user (and the recipe
loader) goes through it.
"""

import asyncio
import base64
import hashlib
import importlib.util
import json
import os
import sys
import zipfile
from copy import deepcopy
from importlib import import_module
from pathlib import Path

import pytest
import yaml

from fastapi import HTTPException

from examples.packages.live2d_pet.kt_live2d.api import (
    companions,
    Binding,
    ControllerRequest,
    bind,
    events,
    update_controller,
)
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

from kohakuterrarium import Terrarium
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.errors import KTError, PackageError, PackageNotInstalledError
from kohakuterrarium.launcher import paths as launcher_paths
from kohakuterrarium.launcher.package_install import PackageInstall
from kohakuterrarium.packages import manifest as manifest_mod
from kohakuterrarium.llm.profiles.backends import (
    load_backends,
    load_yaml_store,
    validate_backend_type,
)
from kohakuterrarium.llm.profiles.resolve import list_all
from kohakuterrarium.modules.plugin import PluginContext
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.api.ext.package_node import PackageNode
from examples.packages.live2d_pet.kt_live2d.actions import ACTION_SETS
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.skills.hints import inject_skill_path_hint
from kohakuterrarium.skills.registry import Skill
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.packages import locations
from kohakuterrarium.packages.install import install_package, uninstall_package
from kohakuterrarium.packages.locations import (
    find_package_root_for_path,
    get_package_path,
    get_package_root,
    read_link,
)
from kohakuterrarium.packages.manifest import (
    _load_manifest,
    get_package_framework_hints,
)
from kohakuterrarium.packages.resolve import (
    ensure_package_importable,
    is_package_ref,
    resolve_package_io,
    resolve_package_path,
    resolve_package_tool,
    resolve_package_trigger,
)
from kohakuterrarium.packages.slots.slots import (
    list_package_commands,
    list_package_drive_registrations,
    list_package_prompts,
    list_package_skills,
    list_package_user_commands,
    resolve_package_command,
    resolve_package_drive_registration,
    resolve_package_prompt,
    resolve_package_skills,
    resolve_package_user_command,
)
from kohakuterrarium.packages.slots.ui import (
    get_package_ui,
    list_package_ui,
    resolve_ui_asset,
)
from kohakuterrarium.packages.walk import get_package_modules, list_packages
from kohakuterrarium.studio.catalog import drive_registrations as drive_catalog
from kohakuterrarium.studio.catalog.packages import packages as studio_packages
from kohakuterrarium.studio.identity.llm.backends import (
    list_backends,
    save_backend_record,
)
from kohakuterrarium.terrarium.drive.errors import DriveValidationError
from kohakuterrarium.terrarium.drive.registration.registration import (
    resolve_registration,
)
from kohakuterrarium.utils.config_dir import config_dir
from tests.helpers.fake_chat import until

pytestmark = pytest.mark.timeout(60)


# ── bundle builders — real on-disk package sources ───────────────


def _write(path: Path, text: str) -> None:
    """Write ``text`` to ``path``, creating parent dirs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_wheel(
    wheel_dir: Path,
    dist_name: str,
    version: str,
    files: dict[str, str],
    *,
    requires: tuple[str, ...] = (),
) -> Path:
    """Write a minimal pure-Python wheel for a fake dependency package."""
    fn = dist_name.replace("-", "_")
    distinfo = f"{fn}-{version}.dist-info"
    meta = ["Metadata-Version: 2.1", f"Name: {dist_name}", f"Version: {version}"]
    meta += [f"Requires-Dist: {req}" for req in requires]
    entries = dict(files)
    entries[f"{distinfo}/METADATA"] = "\n".join(meta) + "\n"
    entries[f"{distinfo}/WHEEL"] = (
        "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    )
    records = []
    path = wheel_dir / f"{fn}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in entries.items():
            data = text.encode("utf-8")
            digest = (
                base64.urlsafe_b64encode(hashlib.sha256(data).digest())
                .rstrip(b"=")
                .decode()
            )
            records.append(f"{name},sha256={digest},{len(data)}")
            zf.writestr(name, data)
        records.append(f"{distinfo}/RECORD,,")
        zf.writestr(f"{distinfo}/RECORD", "\n".join(records) + "\n")
    return path


def _write_dist_info(site_dir: Path, dist_name: str, version: str) -> None:
    """Write only the dist-info metadata of a release-shipped distribution."""
    fn = dist_name.replace("-", "_")
    _write(
        site_dir / f"{fn}-{version}.dist-info" / "METADATA",
        f"Metadata-Version: 2.1\nName: {dist_name}\nVersion: {version}\n",
    )


def _sha_tree(root: Path) -> dict[str, str]:
    """Return {relative path: sha256} for every file under ``root``."""
    if not root.exists():
        return {}
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return out


def _skill(root: Path, rel: str, desc: str, body: str, extra: str = "") -> None:
    """Write a folder-form skill with minimal frontmatter."""
    name = rel.rsplit("/", 1)[1]
    _write(
        root / rel / "SKILL.md",
        f"---\nname: {name}\ndescription: {desc}\n{extra}---\n\n{body}\n",
    )


def _make_creature_bundle(
    root: Path,
    pkg_name: str,
    *,
    creature_name: str = "swe",
    version: str = "1.0.0",
) -> Path:
    """Build a real creature-bundle source dir, return its path.

    Mirrors the ``kt-biome`` layout: a ``kohaku.yaml`` manifest at the
    root with a ``creatures:`` list, and a ``creatures/<name>/config.yaml``
    on disk. Deliberately carries NO ``python_dependencies`` /
    ``requirements.txt`` so install never shells out to ``pip``.
    """
    src = root / f"{pkg_name}-src"
    manifest = {
        "name": pkg_name,
        "version": version,
        "description": f"{pkg_name} test bundle",
        "creatures": [
            {
                "name": creature_name,
                "path": f"creatures/{creature_name}",
                "description": "test creature",
            }
        ],
        "tools": [
            {
                "name": f"{pkg_name}_tool",
                "module": f"{pkg_name}.tools.thing",
                "class": "ThingTool",
                "description": "a package-declared tool",
            }
        ],
    }
    _write(src / "kohaku.yaml", yaml.safe_dump(manifest, sort_keys=False))
    _write(
        src / "creatures" / creature_name / "config.yaml",
        yaml.safe_dump(
            {
                "name": creature_name,
                "description": "test creature",
                "model": "test-model",
            },
            sort_keys=False,
        ),
    )
    _write(
        src / "creatures" / creature_name / "system.md",
        f"You are the {creature_name} creature from {pkg_name}.\n",
    )
    return src


def _make_terrarium_bundle(root: Path, pkg_name: str) -> Path:
    """Build a real terrarium-bundle source dir, return its path."""
    src = root / f"{pkg_name}-src"
    manifest = {
        "name": pkg_name,
        "version": "2.1.0",
        "description": f"{pkg_name} terrarium bundle",
        "terrariums": [
            {
                "name": "duo",
                "path": "terrariums/duo",
                "description": "two-creature recipe",
            }
        ],
    }
    _write(src / "kohaku.yaml", yaml.safe_dump(manifest, sort_keys=False))
    _write(
        src / "terrariums" / "duo" / "terrarium.yaml",
        yaml.safe_dump({"name": "duo", "creatures": []}, sort_keys=False),
    )
    return src


def _make_extension_bundle(
    root: Path,
    pkg_name: str,
    *,
    io_name: str,
    trigger_name: str,
    slot_suffix: str = "",
) -> Path:
    """Build an extension-only bundle: a manifest declaring ``io:`` and
    ``triggers:`` entries plus ``framework_hints``, with NO creatures/ or
    terrariums/ dir. This exercises the manifest-slot resolvers
    (``resolve_package_io`` / ``resolve_package_trigger``) and the
    ``_validate_package`` "extension modules only" path.

    When ``slot_suffix`` is given, the manifest ALSO declares the four
    cluster-1 manifest slots (``skills`` / ``commands`` / ``user_commands``
    / ``prompts``) so the ``packages.slots`` resolvers have real targets;
    the suffix keeps entry names distinct so two such bundles don't
    collide.
    """
    src = root / f"{pkg_name}-src"
    manifest = {
        "name": pkg_name,
        "version": "0.1.0",
        "description": f"{pkg_name} extension bundle",
        "framework_hints": {"tool_call_format": "xml", "max_turns": 12},
        "io": [
            {
                "name": io_name,
                "module": f"{pkg_name}.io.thing",
                "class": "ThingIO",
            }
        ],
        "triggers": [
            {
                "name": trigger_name,
                "module": f"{pkg_name}.triggers.thing",
                "class_name": "ThingTrigger",
            }
        ],
    }
    if slot_suffix:
        manifest["skills"] = [
            {"name": f"skill_{slot_suffix}", "path": f"skills/{slot_suffix}.md"}
        ]
        manifest["commands"] = [
            {
                "name": f"cmd_{slot_suffix}",
                "module": f"{pkg_name}.commands.thing",
                "class": "ThingCommand",
            }
        ]
        manifest["user_commands"] = [
            {
                "name": f"slash_{slot_suffix}",
                "module": f"{pkg_name}.usercmds.thing",
                "class_name": "ThingSlash",
            }
        ]
        manifest["prompts"] = [
            {"name": f"frag_{slot_suffix}", "path": f"prompts/{slot_suffix}.md"}
        ]
        # The prompt fragment must exist on disk — resolve_package_prompt
        # drops a fragment whose file is missing.
        _write(
            src / "prompts" / f"{slot_suffix}.md",
            f"Shared prompt fragment {slot_suffix}.\n",
        )
    _write(src / "kohaku.yaml", yaml.safe_dump(manifest, sort_keys=False))
    return src


def _make_drive_registration_bundle(
    root: Path, pkg_name: str, *, reg_name: str = "watch"
) -> Path:
    """Build a bundle declaring a ``drive_registrations:`` manifest slot plus a
    real, importable registration module. The manifest lists the descriptor;
    the module is imported only on an explicit resolve (design §8.2)."""
    src = root / f"{pkg_name}-src"
    manifest = {
        "name": pkg_name,
        "version": "0.1.0",
        "description": f"{pkg_name} drive bundle",
        "drive_registrations": [
            {
                "name": reg_name,
                "kind": reg_name,
                "module": "kt_watch_reg",
                "class": "WatchDriveRegistration",
                "description": "watch until stable",
            }
        ],
    }
    _write(src / "kohaku.yaml", yaml.safe_dump(manifest, sort_keys=False))
    _write(
        src / "kt_watch_reg.py",
        "from kohakuterrarium.terrarium.drive.registration.registration import (\n"
        "    DriveRegistrationDescriptor,\n)\n\n\n"
        "class WatchDriveRegistration:\n"
        f"    name = {reg_name!r}\n"
        f"    kind = {reg_name!r}\n"
        "    schema_version = 1\n\n"
        "    def descriptor(self):\n"
        "        return DriveRegistrationDescriptor(\n"
        f"            name={reg_name!r}, kind={reg_name!r}, schema_version=1\n"
        "        )\n",
    )
    return src


def _make_llm_backend_bundle(root: Path, pkg_name: str) -> Path:
    """Build a bundle declaring an ``llm_backends:`` type plus two presets on it."""
    src = root / f"{pkg_name}-src"
    manifest = {
        "name": pkg_name,
        "version": "0.1.0",
        "llm_backends": [
            {
                "name": "echo",
                "module": "kt_echo_backend",
                "class": "EchoProvider",
                "credentials": "external",
                "display_name": "Echo of the hills",
            }
        ],
        "llm_presets": [
            {"name": "echo-small", "provider": "echo", "model": "small-1"},
            {"name": "echo-large", "provider": "echo", "model": "large-1"},
        ],
    }
    _write(src / "kohaku.yaml", yaml.safe_dump(manifest, sort_keys=False))
    _write(
        src / "kt_echo_backend.py",
        "from kohakuterrarium.llm.base import BaseLLMProvider, ChatResponse, LLMConfig\n\n\n"
        "class EchoProvider(BaseLLMProvider):\n"
        "    @classmethod\n"
        "    def from_profile(cls, profile):\n"
        "        return cls(LLMConfig(model=profile.model))\n\n"
        "    async def _stream_chat(self, messages, *, tools=None, **kwargs):\n"
        "        text = messages[-1].get('content')\n"
        "        if isinstance(text, list):\n"
        "            text = ' '.join(p.get('text', '') for p in text)\n"
        "        yield f'{self.config.model} heard {text}'\n\n"
        "    async def _complete_chat(self, messages, **kwargs):\n"
        "        return ChatResponse('ok', 'stop', {}, self.config.model)\n",
    )
    return src


def _make_bare_bundle(root: Path, pkg_name: str) -> Path:
    """A bundle with NO creatures/, NO terrariums/, NO extension modules
    — exercises the ``_validate_package`` warning path. Uses the
    ``kohaku.yml`` (alternate extension) manifest filename."""
    src = root / f"{pkg_name}-src"
    _write(
        src / "kohaku.yml",
        yaml.safe_dump({"name": pkg_name, "version": "0.0.1"}, sort_keys=False),
    )
    return src


# ── fixtures ─────────────────────────────────────────────────────


@pytest.fixture
def packages_dir(tmp_path, monkeypatch):
    """Redirect the packages dir to a per-test tmpdir.

    ``packages.locations.PACKAGES_DIR`` is the documented test hook —
    ``packages_dir()`` reads it live, so ``install_package`` /
    ``list_packages`` / ``resolve_package_path`` AND every studio /
    API consumer (all of which now call ``packages_dir()`` instead of
    capturing the constant) land here.
    """
    target = tmp_path / "kt-packages"
    monkeypatch.setattr(locations, "PACKAGES_DIR", target)
    return target


@pytest.fixture
def bundle_root(tmp_path):
    """A scratch dir holding bundle *sources* (kept separate from installs)."""
    root = tmp_path / "sources"
    root.mkdir()
    return root


# ── workflows ────────────────────────────────────────────────────


class TestPackagesIntegration:
    """End-to-end usage workflows for the kt package system.

    Each method is one fat workflow run start-to-finish: build a real
    bundle on disk, install it, observe it through every read path the
    codebase uses, then tear it down — asserting the actual filesystem
    state and manifest content at each step, never a shape.
    """

    async def test_install_list_info_resolve_uninstall_lifecycle(
        self, packages_dir, bundle_root, tmp_path, monkeypatch
    ):
        """The full ``kt install`` → ``list`` → ``info`` → ``resolve`` →
        install-2nd → ``uninstall`` → ``list`` lifecycle.

        This is the exact path a user takes with the ``kt`` CLI, driven
        through the same ``studio/catalog/packages/packages.py`` ops the CLI
        calls, cross-checked against the low-tier library.
        """
        # ---- before any install: the packages dir does not exist yet,
        # so every enumerate path is empty (not an error). ----
        assert not packages_dir.exists()
        assert list_packages() == []
        assert studio_packages.list_installed_packages() == []
        assert get_package_root("alpha") is None

        # ---- build a real creature bundle source on disk ----
        src = _make_creature_bundle(bundle_root, "alpha", creature_name="swe")
        assert (src / "kohaku.yaml").is_file()

        # ---- kt install <local-path> ----
        name = studio_packages.install_package_op(str(src))
        assert name == "alpha"
        installed = packages_dir / "alpha"
        # A non-editable install is a real copytree, not a pointer.
        assert installed.is_dir()
        assert (installed / "kohaku.yaml").is_file()
        assert (installed / "creatures" / "swe" / "config.yaml").is_file()
        assert (installed / "creatures" / "swe" / "system.md").read_text(
            encoding="utf-8"
        ) == "You are the swe creature from alpha.\n"
        # The copy is independent of the source: mutating the source
        # afterwards must not change the installed package.
        (src / "creatures" / "swe" / "system.md").write_text(
            "MUTATED SOURCE\n", encoding="utf-8"
        )
        assert (installed / "creatures" / "swe" / "system.md").read_text(
            encoding="utf-8"
        ) == "You are the swe creature from alpha.\n"

        # ---- the public façade (E10): the documented surface works ----
        # ``kohakuterrarium.packages`` re-exports the whole programmatic
        # API lazily; ``ensure()`` is the idempotent install primitive
        # scripts put at the top of a batch job.
        import kohakuterrarium.packages as kt_packages

        assert kt_packages.packages_dir() == packages_dir
        assert kt_packages.ensure(str(src)) == "alpha"  # installed → no-op
        # The no-op really was a no-op: the mutated source did NOT get
        # re-copied over the installed tree.
        assert (installed / "creatures" / "swe" / "system.md").read_text(
            encoding="utf-8"
        ) == "You are the swe creature from alpha.\n"
        assert [p["name"] for p in kt_packages.list_packages()] == ["alpha"]
        assert kt_packages.resolve_package_path("@alpha") == installed.resolve()
        with pytest.raises(kt_packages.PackageNotInstalledError):
            kt_packages.resolve_package_path("@ghostpkg/x")

        # ---- kt list ----
        listed = studio_packages.list_installed_packages()
        assert [p["name"] for p in listed] == ["alpha"]
        alpha = listed[0]
        assert alpha["version"] == "1.0.0"
        assert alpha["editable"] is False
        assert Path(alpha["path"]) == installed.resolve()
        assert [c["name"] for c in alpha["creatures"]] == ["swe"]

        # ---- kt info: the manifest the codebase reads back ----
        manifest = _load_manifest(get_package_root("alpha"))
        assert manifest["name"] == "alpha"
        assert manifest["description"] == "alpha test bundle"
        assert manifest["creatures"][0]["path"] == "creatures/swe"
        # get_package_modules is what bootstrap uses to enumerate a slot.
        tools = get_package_modules("alpha", "tools")
        assert len(tools) == 1
        assert tools[0]["name"] == "alpha_tool"
        assert tools[0]["module"] == "alpha.tools.thing"

        # ---- resolve a @pkg/path reference (recipe loader path) ----
        ref = "@alpha/creatures/swe"
        assert is_package_ref(ref) is True
        assert is_package_ref("creatures/swe") is False
        resolved = resolve_package_path(ref)
        assert resolved == (installed / "creatures" / "swe").resolve()
        assert (resolved / "config.yaml").is_file()
        # Resolving the bare package root works too.
        assert resolve_package_path("@alpha") == installed.resolve()
        # A path that doesn't exist in the package is a hard error.
        with pytest.raises(FileNotFoundError):
            resolve_package_path("@alpha/creatures/nonexistent")
        # A ref that doesn't start with @ is a ValueError, not a miss.
        with pytest.raises(ValueError, match="must start with @"):
            resolve_package_path("alpha/creatures/swe")
        # The package-scanner resolver (bootstrap tool lookup) finds it.
        assert resolve_package_tool("alpha_tool") == (
            "alpha.tools.thing",
            "ThingTool",
        )
        # ...and returns None for a tool no installed package declares.
        assert resolve_package_tool("no_such_tool") is None

        # ---- get_package_path / get_package_modules edge paths ----
        # get_package_path is an alias for get_package_root.
        assert get_package_path("alpha") == installed.resolve()
        assert get_package_path("ghost") is None
        # get_package_modules on a missing package -> [] (not an error).
        assert get_package_modules("ghost", "tools") == []
        # ...and on a manifest slot the bundle didn't declare -> [].
        assert get_package_modules("alpha", "plugins") == []

        # ---- ensure_package_importable: adds the pkg root to sys.path ----
        import sys as _sys

        before = list(_sys.path)
        try:
            assert ensure_package_importable("alpha") is True
            assert str(installed.resolve()) in _sys.path
            # Idempotent: a second call still returns True, no duplicate.
            assert ensure_package_importable("alpha") is True
            assert _sys.path.count(str(installed.resolve())) == 1
            # A package that isn't installed -> False, sys.path untouched.
            assert ensure_package_importable("ghost") is False
        finally:
            _sys.path[:] = before

        # ---- find_package_root_for_path: walk up to the manifest ----
        # From a file deep inside the package, the resolver walks up to
        # the dir holding kohaku.yaml — this is how a creature whose
        # config lives in <pkg>/creatures/<n>/ finds its package root.
        deep_file = installed / "creatures" / "swe" / "config.yaml"
        assert find_package_root_for_path(deep_file) == installed.resolve()
        # From the package dir itself -> the package dir.
        assert find_package_root_for_path(installed) == installed.resolve()
        # None input and a path with no manifest ancestor -> None.
        assert find_package_root_for_path(None) is None
        assert find_package_root_for_path(bundle_root) is None

        # ---- get_package_framework_hints: the manifest's hints block ----
        # alpha's manifest carries no framework_hints -> empty dict.
        assert get_package_framework_hints(get_package_root("alpha")) == {}
        # None input -> empty dict (no manifest to read).
        assert get_package_framework_hints(None) == {}

        # ---- the engine chokepoint: add_creature("@pkg/...") ----
        # The headline E1 contract: every config-loading entry point
        # accepts @refs because ``load_agent_config`` resolves them —
        # no caller-side pre-resolution.  Drive the real engine.
        engine = Terrarium(pwd=str(bundle_root))
        try:
            creature = await engine.add_creature(
                "@alpha/creatures/swe", start=False, llm=ScriptedLLM(["ack"])
            )
            assert creature.name == "swe"
            # The agent was really built from the INSTALLED copy.
            assert (
                creature.agent.config.agent_path
                == (installed / "creatures" / "swe").resolve()
            )
            peer = await engine.add_creature(
                "@alpha/creatures/swe",
                name="pet-peer",
                start=False,
                llm=ScriptedLLM([]),
            )
            await engine.connect(creature, peer, channel="pet-tasks")
            await engine.wire_output(creature, peer.creature_id)
            await engine._runtime_prompt.refresh_creature(creature)
            graph_prompt = (
                creature.agent.controller.conversation.get_system_message().content
            )
            graph_section = graph_prompt[graph_prompt.index("<!-- runtime-graph -->") :]
            service = LocalTerrariumService(engine)
            pet_source = Path(__file__).parents[2] / "examples/packages/live2d_pet"
            studio_packages.install_package_op(
                str(pet_source), editable=True, deps="never"
            )
            node = PackageNode("live2d-pet-demo", service, lambda: [])
            assert (await companions(node))["companions"] == []
            request = Binding(
                lease="test-ui",
                enabled=True,
                sessionId=creature.graph_id,
                creatureId=creature.creature_id,
                model="dragon",
            )
            context = ToolContext(
                agent_name=creature.name,
                session=creature.agent.session,
                working_dir=bundle_root,
                agent=creature.agent,
            )
            skill_tool = creature.agent.registry.get_tool("skill")
            original_model = creature.agent.config.llm_profile
            original_provider = creature.agent.llm
            skill_args = {"name": "live2d-expression"}
            assert (await skill_tool.execute(skill_args, context)).error
            assert (await bind(request, node, service))["enabled"]
            assert (
                graph_section
                in creature.agent.controller.conversation.get_system_message().content
            )
            prompt = creature.agent._controller_config.system_prompt
            assert "`live2d-expression`" in prompt
            assert "Automatic work-state animation already covers" not in prompt
            skill_result = await skill_tool.execute(skill_args, context)
            assert not skill_result.error
            assert (
                "Automatic work-state animation already covers" in skill_result.output
            )
            assert "Skill directory:" in skill_result.output
            assert creature.agent.config.llm_profile == original_model
            assert creature.agent.llm is original_provider
            tool = creature.agent.registry.get_tool("l2d")
            assert tool is not None
            assert (await companions(node))["companions"] == []
            await tool.execute(
                {"operation": "perform", "action": "listen", "seconds": 2}
            )
            delivered = await events("test-ui", node)
            assert delivered["command"]["action"] == "listen"
            with pytest.raises((HTTPException, KTError)):
                await events("another-ui", node)
            with pytest.raises((HTTPException, KTError)):
                await bind(
                    request.model_copy(update={"sessionId": "wrong-session"}),
                    node,
                    service,
                )
            assert creature.agent.registry.get_tool("l2d") is tool
            await bind(Binding(lease="another-ui", enabled=False), node, service)
            assert creature.agent.registry.get_tool("l2d") is tool
            await bind(Binding(lease="test-ui", enabled=False), node, service)
            assert (
                graph_section
                in creature.agent.controller.conversation.get_system_message().content
            )
            assert creature.agent.registry.get_tool("l2d") is None
            assert (await skill_tool.execute(skill_args, context)).error
            assert (
                "`live2d-expression`"
                not in creature.agent._controller_config.system_prompt
            )
            assert creature.agent.llm is original_provider
            assert (
                await tool.execute({"operation": "perform", "action": "listen"})
            ).error
            await bind(request, node, service)
            import_module("kt_live2d.bindings").remove_binding(engine)
            assert creature.agent.registry.get_tool("l2d") is None
            assert (await skill_tool.execute(skill_args, context)).error
            with pytest.raises((HTTPException, KTError), match="Companion"):
                await bind(request.model_copy(update={"mode": "agent"}), node, service)
            assert creature.agent.registry.get_tool("l2d") is None
            companion_llm = ScriptedLLM(
                [
                    ScriptEntry(
                        "[/l2d]@@operation=perform\n@@action=nod\n@@seconds=2\n[l2d/]",
                        match="greet visually",
                    ),
                    "Hello!",
                ]
            )
            companion_config = load_agent_config("@live2d-pet-demo/creatures/companion")
            companion_config.tool_format = "bracket"
            companion = await engine.add_creature(
                companion_config,
                start=True,
                llm=companion_llm,
                io="headless",
                session=False,
            )
            configured_tool = companion.agent.registry.get_tool("l2d")
            assert (await companions(node))["companions"] == [
                {
                    "sessionId": companion.graph_id,
                    "creatureId": companion.creature_id,
                    "label": companion.name or companion.config_name,
                }
            ]
            assert configured_tool.purpose == "companion"
            assert (await configured_tool.execute({"operation": "actions"})).error
            owner = (
                await update_controller(
                    ControllerRequest(client="page-one", operation="claim"), node
                )
            )["controller"]
            dedicated = request.model_copy(
                update={
                    "controller": owner["token"],
                    "lease": "companion-ui",
                    "mode": "agent",
                    "sessionId": companion.graph_id,
                    "creatureId": companion.creature_id,
                }
            )
            assert (await bind(dedicated, node, service))["mode"] == "agent"
            assert companion.agent.registry.get_tool("l2d") is configured_tool
            assert companion_llm.call_count == 0
            result = await companion.run("greet visually", timeout=10)
            assert result.ok
            assert (await events("companion-ui", node))["command"]["action"] == "nod"
            with pytest.raises((HTTPException, KTError)):
                await update_controller(
                    ControllerRequest(client="page-two", operation="claim"), node
                )
            # Its tool runs in the background, so it speaks once more after that.
            await until(lambda: companion_llm.call_count == 2)
            calls = companion_llm.call_count
            replacement = (
                await update_controller(
                    ControllerRequest(
                        client="page-two", operation="takeover", token=owner["token"]
                    ),
                    node,
                )
            )["controller"]
            assert (await configured_tool.execute({"operation": "actions"})).error
            with pytest.raises((HTTPException, KTError), match="Controller changed"):
                await bind(dedicated, node, service)
            dedicated = dedicated.model_copy(
                update={"controller": replacement["token"]}
            )
            await bind(dedicated, node, service)
            assert companion_llm.call_count == calls
            catalog = deepcopy(ACTION_SETS["dragon"])
            catalog["label"] = "My companion"
            catalog["actions"]["acknowledge"] = catalog["actions"].pop("nod")
            await bind(
                dedicated.model_copy(update={"actionSet": catalog}), node, service
            )
            inventory = json.loads(
                (await configured_tool.execute({"operation": "actions"})).output
            )
            assert (
                "acknowledge" in inventory["actions"]
                and "nod" not in inventory["actions"]
            )
            with pytest.raises((HTTPException, KTError)):
                await bind(
                    dedicated.model_copy(update={"actionSet": {"model": "other"}}),
                    node,
                    service,
                )
            assert configured_tool.catalog["label"] == "My companion"
            companion_skill = companion.agent.skills.get("live2d-expression")
            import_module("kt_live2d.bindings").remove_binding(engine)
            assert companion.agent.registry.get_tool("l2d") is configured_tool
            assert not companion_skill.enabled
            assert (await configured_tool.execute({"operation": "actions"})).error
            companion_skill.enabled = True
            await bind(dedicated, node, service)
            import_module("kt_live2d.bindings").remove_binding(engine)
            assert companion_skill.enabled
            assert companion.agent.llm is companion_llm
            await engine.remove_creature(companion)
            assert (await companions(node))["companions"] == []
            await update_controller(
                ControllerRequest(
                    client="page-two", operation="release", token=replacement["token"]
                ),
                node,
            )
            other_skill = Skill(
                "live2d-expression", "User skill", "Keep user instructions"
            )
            creature.agent.skills.add(other_skill)
            with pytest.raises((HTTPException, KTError), match="already owns"):
                await bind(request, node, service)
            assert creature.agent.skills.get("live2d-expression") is other_skill
            assert creature.agent.registry.get_tool("l2d") is None
            assert studio_packages.uninstall_package_op("live2d-pet-demo")
            # A bad ref out of the same entry point is a typed error.
            with pytest.raises(PackageNotInstalledError):
                await engine.add_creature("@ghostpkg/creatures/x", start=False)
        finally:
            await engine.shutdown()

        # ---- install a second package ----
        src2 = _make_terrarium_bundle(bundle_root, "beta")
        name2 = studio_packages.install_package_op(str(src2))
        assert name2 == "beta"
        assert {p["name"] for p in list_packages()} == {"alpha", "beta"}
        # @beta resolves independently of @alpha.
        assert (
            resolve_package_path("@beta/terrariums/duo")
            == (packages_dir / "beta" / "terrariums" / "duo").resolve()
        )

        # ---- an extension-only bundle: io/trigger manifest resolvers ----
        # Install via the low-level install_package (the install.py
        # entrypoint), not the studio op, to exercise that path too.
        ext_src = _make_extension_bundle(
            bundle_root,
            "ext1",
            io_name="discord_io",
            trigger_name="cron_trigger",
            slot_suffix="one",
        )
        assert install_package(str(ext_src)) == "ext1"
        # resolve_package_io / resolve_package_trigger scan installed
        # packages' manifest slots — bootstrap uses these to find
        # package-declared io / trigger classes.
        assert resolve_package_io("discord_io") == ("ext1.io.thing", "ThingIO")
        # ``class_name`` is accepted as an alias for ``class``.
        assert resolve_package_trigger("cron_trigger") == (
            "ext1.triggers.thing",
            "ThingTrigger",
        )
        # A name no package declares -> None.
        assert resolve_package_io("nonexistent_io") is None
        assert resolve_package_trigger("nonexistent_trigger") is None
        # framework_hints from this bundle's manifest are coerced to str.
        assert get_package_framework_hints(get_package_root("ext1")) == {
            "tool_call_format": "xml",
            "max_turns": "12",
        }

        # ---- packages.slots: the cluster-1 manifest-slot resolvers ----
        # ext1 declares skills / commands / user_commands / prompts —
        # these are how skill discovery + controller-command registration
        # + Jinja {% include %} find package-declared entries.
        assert resolve_package_skills("ext1") == [
            {"name": "skill_one", "path": "skills/one.md"}
        ]
        # An installed package with no skills slot -> empty list; a
        # package that isn't installed at all -> None.
        assert resolve_package_skills("alpha") == []
        assert resolve_package_skills("ghostpkg") is None
        assert list_package_skills() == {
            "skill_one": {"name": "skill_one", "path": "skills/one.md"}
        }
        # commands: resolved by name; ``class`` key.
        assert resolve_package_command("cmd_one") == {
            "name": "cmd_one",
            "module": "ext1.commands.thing",
            "class": "ThingCommand",
        }
        assert resolve_package_command("no_such_cmd") is None
        assert set(list_package_commands()) == {"cmd_one"}
        # user_commands: resolved by name; ``class_name`` alias key.
        assert resolve_package_user_command("slash_one") == {
            "name": "slash_one",
            "module": "ext1.usercmds.thing",
            "class_name": "ThingSlash",
        }
        assert resolve_package_user_command("no_such_slash") is None
        assert set(list_package_user_commands()) == {"slash_one"}
        # prompts: resolved to an absolute on-disk path under the install.
        frag_path = resolve_package_prompt("frag_one")
        assert frag_path == (get_package_root("ext1") / "prompts" / "one.md").resolve()
        assert frag_path.read_text(encoding="utf-8") == "Shared prompt fragment one.\n"
        assert resolve_package_prompt("no_such_frag") is None
        assert list_package_prompts() == {"frag_one": frag_path}

        # A SECOND package declaring the SAME io name -> collision is a
        # hard ValueError naming both packages (io / trigger name clashes
        # are load-time errors per the extension-point design).
        ext_src2 = _make_extension_bundle(
            bundle_root,
            "ext2",
            io_name="discord_io",
            trigger_name="other_trigger",
            slot_suffix="two",
        )
        assert install_package(str(ext_src2)) == "ext2"
        with pytest.raises(ValueError, match="Collision for io"):
            resolve_package_io("discord_io")
        # Distinct trigger names from the two packages still resolve fine.
        assert resolve_package_trigger("other_trigger") == (
            "ext2.triggers.thing",
            "ThingTrigger",
        )
        # With both ext1 + ext2 installed, the slot enumerators now see
        # BOTH packages' distinct entries merged into one dict.
        assert set(list_package_commands()) == {"cmd_one", "cmd_two"}
        assert set(list_package_skills()) == {"skill_one", "skill_two"}
        assert set(list_package_prompts()) == {"frag_one", "frag_two"}

        # ---- a THIRD package re-declaring ext1's command name -> the
        # slot collision policy hard-errors (single-name lookup AND bulk
        # enumeration), naming the conflicting packages.
        ext_src3 = bundle_root / "ext3-src"
        _write(
            ext_src3 / "kohaku.yaml",
            yaml.safe_dump(
                {
                    "name": "ext3",
                    "version": "0.1.0",
                    "commands": [
                        {
                            "name": "cmd_one",  # clashes with ext1
                            "module": "ext3.commands.thing",
                            "class": "ThingCommand",
                        }
                    ],
                },
                sort_keys=False,
            ),
        )
        assert install_package(str(ext_src3)) == "ext3"
        with pytest.raises(ValueError, match="Collision for commands"):
            resolve_package_command("cmd_one")
        with pytest.raises(ValueError, match="Collision for commands"):
            list_package_commands()
        uninstall_package("ext3")
        # With ext3 gone the collision clears.
        assert resolve_package_command("cmd_one")["module"] == "ext1.commands.thing"

        uninstall_package("ext1")
        uninstall_package("ext2")
        # All slot resolvers go quiet once the declaring packages are gone.
        assert list_package_skills() == {}
        assert resolve_package_command("cmd_one") is None
        assert resolve_package_prompt("frag_one") is None

        # ---- drive_registrations: slot (Drive runtime resource, design §8.2) ----
        # A package declares a Drive kind registration. Discovery lists the
        # descriptor WITHOUT importing the implementation module; the import
        # happens only on an explicit resolve/validate.
        drv_src = _make_drive_registration_bundle(bundle_root, "drivepkg")
        assert install_package(str(drv_src)) == "drivepkg"
        entry = resolve_package_drive_registration("watch")
        assert entry["kind"] == "watch"
        assert entry["module"] == "kt_watch_reg"
        assert set(list_package_drive_registrations()) == {"watch"}
        # Studio catalog surfaces builtin generic + this installed registration,
        # with provenance, still without importing the module.
        catalog_names = {e["name"] for e in drive_catalog.list_drive_registrations()}
        assert {"generic", "watch"} <= catalog_names
        installed = drive_catalog.installed_descriptors()
        assert [d.name for d in installed] == ["watch"]
        assert installed[0].source_package == "drivepkg"
        # R1-19: with the package root OFF sys.path, discovery stays import-free
        # AND the catalog's own resolution boundary prepares the import path —
        # the caller does NOT pre-call ensure_package_importable.
        import sys as _sys

        before_path = list(_sys.path)
        _sys.modules.pop("kt_watch_reg", None)
        pkg_root = str((packages_dir / "drivepkg").resolve())
        if pkg_root in _sys.path:
            _sys.path.remove(pkg_root)
        try:
            # Discovery imports nothing.
            drive_catalog.list_drive_registrations()
            drive_catalog.installed_descriptors()
            assert "kt_watch_reg" not in _sys.modules
            assert pkg_root not in _sys.path
            # Enabling through the supported resolver succeeds even though
            # the root was never manually added to sys.path.
            reg = drive_catalog.instantiate_registration("watch")
            assert reg.name == "watch" and reg.kind == "watch"
            listed = drive_catalog.list_drive_registrations_status({"watch"})
            [enabled] = [one for one in listed if one["name"] == "watch"]
            assert enabled["loaded"] is True and enabled["kind"] == "watch"
            # The low-level resolver still works when handed a ready descriptor.
            assert ensure_package_importable("drivepkg") is True
            assert resolve_registration(installed[0]).kind == "watch"
        finally:
            _sys.path[:] = before_path
            _sys.modules.pop("kt_watch_reg", None)
        # Collision variant: a second package re-declaring the name is a hard
        # error for both the slots resolver and the studio catalog (§8.2).
        drv_src2 = _make_drive_registration_bundle(bundle_root, "drivepkg2")
        assert install_package(str(drv_src2)) == "drivepkg2"
        with pytest.raises(ValueError, match="Collision for drive_registrations"):
            resolve_package_drive_registration("watch")
        with pytest.raises(
            DriveValidationError, match="duplicate drive registration name 'watch'"
        ):
            drive_catalog.installed_descriptors()
        uninstall_package("drivepkg")
        uninstall_package("drivepkg2")
        assert list_package_drive_registrations() == {}

        # ---- llm_backends: slot (package-provided LLM backend type) ----
        import sys as _sys

        before_path = list(_sys.path)
        try:
            llm_src = _make_llm_backend_bundle(bundle_root, "echopkg")
            assert install_package(str(llm_src)) == "echopkg"
            assert validate_backend_type("echo") == "echo"
            assert load_backends()["echo"].backend_type == "echo"
            # Pages show the name the package gives its provider, others have none.
            titles = {row["name"]: row["title"] for row in list_backends()}
            assert (titles["echo"], titles["openai"]) == ("Echo of the hills", "")
            echoes = [m for m in list_all() if m["provider"] == "echo"]
            assert {m["provider_title"] for m in echoes} == {"Echo of the hills"}
            # Discovery alone imports nothing from the package.
            assert "kt_echo_backend" not in _sys.modules
            engine = Terrarium()
            try:
                with real_llm_providers():
                    creature = await engine.add_creature(
                        "@alpha/creatures/swe", llm="echo/echo-small"
                    )
                agent = creature.agent
                assert type(agent.llm).__name__ == "EchoProvider"
                assert agent.llm.config.model == "small-1"
                ctx = PluginContext(_host_agent=agent)
                before = ctx.model_identity
                assert (before.provider, before.preset, before.model) == (
                    "echo",
                    "echo-small",
                    "small-1",
                )
                result = await agent.run("ping")
                assert "small-1 heard ping" in result.text
                # Model switch goes through the same package dispatch.
                with real_llm_providers():
                    assert agent.switch_model("echo/echo-large") == "echo/echo-large"
                assert agent.llm.config.model == "large-1"
                assert ctx.model_identity.preset == "echo-large"
                assert ctx.model_identity.model == "large-1"
                assert before.model == "small-1"
                result = await agent.run("again")
                assert "large-1 heard again" in result.text
            finally:
                await engine.shutdown()
            # Saving an unrelated backend never freezes the package record.
            save_backend_record("mine", "openai", base_url="https://x")
            assert "echo" not in (load_yaml_store().get("backends") or {})
            uninstall_package("echopkg")
            with pytest.raises(ValueError, match="Unsupported"):
                validate_backend_type("echo")
            assert "echo" not in load_backends()
        finally:
            _sys.path[:] = before_path
            _sys.modules.pop("kt_echo_backend", None)

        # ---- a bare bundle (no creatures/terrariums/extensions) ----
        # Install still succeeds (validation only WARNS); the manifest is
        # read from the alternate ``kohaku.yml`` filename.
        bare_src = _make_bare_bundle(bundle_root, "bare1")
        assert install_package(str(bare_src)) == "bare1"
        bare_manifest = _load_manifest(get_package_root("bare1"))
        assert bare_manifest["name"] == "bare1"
        assert bare_manifest["version"] == "0.0.1"
        # A package dir with NO manifest at all -> a synthetic
        # ``{"name": <dir>}`` manifest (the _load_manifest fallback).
        nomanifest_dir = packages_dir / "no_manifest_pkg"
        nomanifest_dir.mkdir(parents=True)
        assert _load_manifest(nomanifest_dir) == {"name": "no_manifest_pkg"}
        uninstall_package("bare1")
        nomanifest_dir.rmdir()

        # ---- ui: slot (dashboard contributions with owners) ----
        # Install → listed with normalized owners → served path stays in
        # the UI root → uninstall removes it from the listing.
        ui_src = bundle_root / "uipkg"
        (ui_src / "ui" / "parts").mkdir(parents=True)
        (ui_src / "ui" / "index.js").write_text("export default () => {}\n")
        (ui_src / "ui" / "parts" / "panel.js").write_text("export {}\n")
        (ui_src / "private.py").write_text("SECRET = 1\n")
        (ui_src / "kohaku.yaml").write_text(
            yaml.safe_dump(
                {
                    "name": "uipkg",
                    "version": "0.2.0",
                    "plugins": [{"name": "qq", "module": "uipkg_ui", "class": "P"}],
                    "tools": [{"name": "qq_send", "module": "uipkg_ui", "class": "T"}],
                    "ui": {
                        "entry": "ui/index.js",
                        "handler": "uipkg_ui:Handler",
                        "contributes": [
                            {"kind": "settings", "id": "login", "label": "Login"},
                            {"kind": "panel", "id": "feed", "owner": "plugin:qq"},
                            {
                                "kind": "tool-renderer",
                                "id": "s",
                                "owner": "tool:qq_send",
                            },
                        ],
                    },
                }
            )
        )
        bad_src = bundle_root / "uibad"
        (bad_src / "ui").mkdir(parents=True)
        (bad_src / "kohaku.yaml").write_text(
            yaml.safe_dump(
                {
                    "name": "uibad",
                    "ui": {
                        "entry": "ui/x.js",
                        "contributes": [
                            {"kind": "panel", "id": "p", "owner": "package"}
                        ],
                    },
                }
            )
        )
        assert install_package(str(ui_src)) == "uipkg"
        assert install_package(str(bad_src)) == "uibad"
        ui_slots = {s.package: s for s in list_package_ui()}
        assert ui_slots["uibad"].error and not ui_slots["uibad"].contributions
        ui_slot = ui_slots["uipkg"]
        assert ui_slot.error == "" and ui_slot.handler == "uipkg_ui:Handler"
        assert [(c.kind, c.owner) for c in ui_slot.contributions] == [
            ("settings", "package:uipkg"),
            ("panel", "plugin:qq"),
            ("tool-renderer", "tool:qq_send"),
        ]
        assert (
            resolve_ui_asset(ui_slot, "parts/panel.js")
            == (get_package_root("uipkg") / "ui" / "parts" / "panel.js").resolve()
        )
        assert resolve_ui_asset(ui_slot, "../private.py") is None
        assert [p["ui"]["entry"] for p in list_packages() if p["name"] == "uipkg"] == [
            "ui/index.js"
        ]
        uninstall_package("uipkg")
        uninstall_package("uibad")
        assert get_package_ui("uipkg") is None and list_package_ui() == []

        pet_source = Path(__file__).parents[2] / "examples/packages/virtual_pet"
        assert install_package(str(pet_source)) == "virtual-pet"
        pet_slot = get_package_ui("virtual-pet")
        assert pet_slot.error == ""
        overlay = next(c for c in pet_slot.contributions if c.kind == "overlay")
        assert overlay.owner == "package:virtual-pet"
        assert overlay.overlay == {
            "anchor": "bottom-right",
            "surface": "window",
            "width": 224,
            "height": 280,
            "draggable": True,
            "resizable": False,
            "clickThrough": True,
            "defaultVisible": True,
            "alwaysOnTop": True,
        }
        assert not _load_manifest(get_package_root("virtual-pet")).get("plugins")
        uninstall_package("virtual-pet")
        assert (
            install_package(str(pet_source), name_override="pet-alias") == "pet-alias"
        )
        renamed_pet = get_package_ui("pet-alias")
        assert renamed_pet.error == ""
        assert [c.owner for c in renamed_pet.contributions] == ["package:pet-alias"] * 2
        assert resolve_ui_asset(renamed_pet, "index.js").is_file()
        assert uninstall_package("pet-alias") is True
        assert get_package_ui("pet-alias") is None

        # ---- real pip: a launcher install whose interpreter site-packages is
        # read-only redirects package dependencies into the private prefix,
        # pinned to the versions the release ships ----
        wheel_dir = tmp_path / "wheels"
        wheel_dir.mkdir()
        _write_wheel(
            wheel_dir,
            "demo-shipped",
            "1.0.0",
            {"demo_shipped/__init__.py": "VALUE = 'shipped'\n"},
        )
        _write_wheel(
            wheel_dir,
            "demo-lib",
            "1.0.0",
            {"demo_lib/__init__.py": "VALUE = 'lib'\n"},
            requires=("demo-shipped>=1.0",),
        )
        _write_wheel(
            wheel_dir,
            "demo-lib",
            "2.0.0",
            {"demo_lib/__init__.py": "VALUE = 'lib2'\n"},
            requires=("demo-shipped>=2.0",),
        )
        fake_release = tmp_path / "fake-release-site"
        _write_dist_info(fake_release, "demo-shipped", "1.0.0")
        prefix = tmp_path / "deps-prefix"
        deps_dirs = launcher_paths.scheme_site_dirs(prefix)
        blocker = tmp_path / "blocker-file"
        blocker.write_text("not a dir", encoding="utf-8")
        probe_payload = {
            "site_dirs": [str(blocker / "site-packages")],
            "prefix": str(prefix),
            "deps_dirs": [str(d) for d in deps_dirs],
            "release_site": str(fake_release),
        }
        pip_args = ["--no-index", "--find-links", str(wheel_dir)]
        with monkeypatch.context() as patch:
            patch.setattr(manifest_mod, "is_launcher_install", lambda: True)
            patch.setattr(manifest_mod, "python_command", lambda: [sys.executable])
            patch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
            patch.setattr(
                manifest_mod, "_probe_environment", lambda python: probe_payload
            )
            assert (
                manifest_mod._pip_install(
                    [*pip_args, "demo-lib==1.0.0"], what="integration"
                )
                is True
            )
            assert any(
                (d / "demo_lib-1.0.0.dist-info").is_dir()
                and (d / "demo_shipped-1.0.0.dist-info").is_dir()
                for d in deps_dirs
            ), sorted(p.name for p in prefix.rglob("*"))
            # a macOS app lets its owner write into it, but it is signed and an
            # update replaces it: dependencies go to the prefix there too
            app_site = tmp_path / "KohakuTerrarium.app" / "Contents" / "site-packages"
            app_site.mkdir(parents=True)
            patch.setitem(probe_payload, "site_dirs", [str(app_site)])
            assert manifest_mod._pip_install(
                [*pip_args, "demo-lib==1.0.0"], what="integration"
            )
            assert list(app_site.iterdir()) == []
            # so does Homebrew, and root into the folder of apt and dnf
            cellar = tmp_path / "Cellar" / "kt" / "3.0.0" / "site-packages"
            cellar.mkdir(parents=True)
            patch.setitem(probe_payload, "site_dirs", [str(cellar)])
            brewed = PackageInstall("brew", "kt", cellar.parent)
            patch.setattr(manifest_mod, "package_install", lambda: brewed)
            assert manifest_mod._pip_install(
                [*pip_args, "demo-lib==1.0.0"], what="integration"
            )
            assert list(cellar.iterdir()) == []
            prefix_before = _sha_tree(prefix)
            release_before = _sha_tree(fake_release)
            with pytest.raises(PackageError, match="its Python dependencies are not"):
                manifest_mod._pip_install(
                    [*pip_args, "demo-lib==2.0.0"], what="integration"
                )
            assert _sha_tree(prefix) == prefix_before
            assert _sha_tree(fake_release) == release_before

            # D3: with the release site on PYTHONPATH the pip interpreter
            # already satisfies demo-shipped from the release, so the
            # --prefix install puts only demo-lib into the prefix. (The uv
            # fallback does not treat PYTHONPATH distributions as installed,
            # so the D3 assertion is pinned for the pip path only.)
            if importlib.util.find_spec("pip") is not None:
                d3_prefix = tmp_path / "d3-prefix"
                d3_deps_dirs = launcher_paths.scheme_site_dirs(d3_prefix)
                patch.setattr(
                    manifest_mod,
                    "_probe_environment",
                    lambda python: {
                        "site_dirs": [str(blocker / "site-packages")],
                        "prefix": str(d3_prefix),
                        "deps_dirs": [str(d) for d in d3_deps_dirs],
                        "release_site": str(fake_release),
                    },
                )
                patch.setenv("PYTHONPATH", str(fake_release))
                manifest_mod._pip_install(
                    [*pip_args, "demo-lib==1.0.0"], what="integration-d3"
                )
                installed = sorted(
                    p.name
                    for d in d3_deps_dirs
                    if d.is_dir()
                    for p in d.iterdir()
                    if p.name.endswith(".dist-info")
                )
                assert installed == ["demo_lib-1.0.0.dist-info"]

        # ---- kt uninstall alpha ----
        assert studio_packages.uninstall_package_op("alpha") is True
        assert not (packages_dir / "alpha").exists()
        # list now shows ONLY beta — alpha is gone, beta untouched.
        remaining = studio_packages.list_installed_packages()
        assert [p["name"] for p in remaining] == ["beta"]
        assert get_package_root("alpha") is None
        # @alpha references now fail; @beta still resolves.
        with pytest.raises(FileNotFoundError):
            resolve_package_path("@alpha/creatures/swe")
        assert resolve_package_path("@beta").is_dir()
        # Uninstalling something already gone returns False (not an error).
        assert studio_packages.uninstall_package_op("alpha") is False
        # beta survives a no-op uninstall of alpha.
        assert {p["name"] for p in list_packages()} == {"beta"}

        # ---- skill discovery policy (#723): per-creature roots -----------
        # `general` derives from nothing and keeps KT defaults; `reviewer` derives
        # from `work`, inheriting its user roots while `project: []` drops project.
        example_src = bundle_root / "example-src"
        _write(example_src / "kohaku.yaml", "name: example\n")
        parents = {"general": "", "work": "general", "reviewer": "work"}
        for name, parent in parents.items():
            base = f"base_config: '@example/creatures/{parent}'\n" if parent else ""
            _write(
                example_src / f"creatures/{name}/config.yaml",
                f"name: {name}\n{base}input: {{type: none}}\noutput: {{type: stdout}}\n",
            )
        assert install_package(str(example_src)) == "example"
        _write(
            config_dir() / "skill-settings.yaml",
            "skill_discovery:\n"
            "  default: {user: [kt], project: [kt]}\n"
            "  '@example/creatures/work': {user: [kt, claude, agents]}\n"
            "  '@example/creatures/reviewer': {project: []}\n",
        )
        home, workspace = Path.home(), bundle_root / "skill-workspace"
        workspace.mkdir()
        (workspace / "notes.target").write_text("target\n", encoding="utf-8")
        _skill(home, ".kohakuterrarium/skills/collide", "KT collision", "KT-BODY")
        _skill(home, ".claude/skills/collide", "Claude collision", "CLAUDE-BODY")
        target_rule = "paths: ['*.target']\n"
        _skill(
            home, ".claude/skills/external-only", "Claude", "EXTERNAL-BODY", target_rule
        )
        _skill(home, ".agents/skills/agents-only", "Agents-only skill", "AGENTS-BODY")
        _skill(
            workspace, ".kt/skills/project-kt", "Project KT skill", "PROJECT-KT-BODY"
        )
        agents = await asyncio.gather(
            *(
                Agent.build(
                    f"@example/creatures/{name}",
                    llm=ScriptedLLM(["ok"]),
                    pwd=str(workspace),
                    io="headless",
                )
                for name in ("general", "reviewer")
            )
        )
        general, reviewer = agents
        assert reviewer.config.package_config_refs == [
            f"@example/creatures/{name}" for name in ("reviewer", "work", "general")
        ]
        assert general.skills.names() == ["collide", "project-kt"]
        assert reviewer.skills.names() == ["agents-only", "collide", "external-only"]
        general_prompt, reviewer_prompt = (
            agent.get_system_prompt() for agent in agents
        )
        assert "- `collide` — KT collision" in general_prompt
        assert "`project-kt`" in general_prompt
        assert "external-only" not in general_prompt
        assert "## Skills" in reviewer_prompt
        assert "- `collide` — Claude collision" in reviewer_prompt
        assert all(
            f"`{s}`" in reviewer_prompt for s in ("external-only", "agents-only")
        )
        assert "project-kt" not in reviewer_prompt
        for agent, expected in (
            (general, {"external-only": None, "collide": "KT-BODY"}),
            (reviewer, {"external-only": "EXTERNAL-BODY", "collide": "CLAUDE-BODY"}),
        ):
            ctx = ToolContext(
                agent_name=agent.config.name,
                session=agent.session,
                working_dir=workspace,
                agent=agent,
            )
            for skill_name, body in expected.items():
                result = await agent.registry.get_tool("skill").execute(
                    {"name": skill_name}, ctx
                )
                if body is None:
                    assert "Unknown skill" in (result.error or "")
                else:
                    assert result.error is None and body in (result.output or "")
        for name, agent in zip(("general", "reviewer"), agents):
            inject_skill_path_hint(agent)
            hint = agent.controller._skill_path_hint or ""
            assert ("external-only" in hint) == (name == "reviewer")
        assert uninstall_package("example") is True

    async def test_a_creature_names_what_a_package_ships(
        self, packages_dir, bundle_root
    ):
        """One package ships a tool, an input, an output and a trigger; a creature
        that only names them hears the input, calls the tool and writes the output."""
        root = bundle_root / "kit"
        _write(
            root / "kohaku.yaml",
            "name: kit\nversion: 1.0.0\n"
            "tools: [{name: clock, module: kit_mod.all, class: Clock}]\n"
            "io:\n  - {name: letters, module: kit_mod.all, class: Letters}\n"
            "  - {name: wall, module: kit_mod.all, class: Wall}\n"
            "triggers: [{name: knock, module: kit_mod.all, class: Knock}]\n",
        )
        _write(root / "kit_mod" / "__init__.py", "")
        _write(
            root / "kit_mod" / "all.py",
            """
import asyncio
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.trigger.base import BaseTrigger

WRITTEN = []

class Clock(BaseTool):
    tool_name = "clock"
    description = "Tells the time."
    execution_mode = ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        return ToolResult(output="noon")

class Letters(BaseInputModule):
    def __init__(self, box):
        super().__init__()
        self.box = [box]

    async def get_input(self):
        if self.box:
            return create_user_input_event(self.box.pop(), source="letters")
        self.exit_requested = True
        return None

class Wall(BaseOutputModule):
    async def write(self, content):
        WRITTEN.append(content)

    async def write_stream(self, chunk):
        WRITTEN.append(chunk)

class Knock(BaseTrigger):
    def __init__(self, prompt=None, times=0):
        super().__init__(prompt=prompt)
        self.times = times

    async def wait_for_trigger(self):
        WRITTEN.append(f"knock {self.times}")
        await asyncio.Event().wait()
""",
        )
        install_package(str(root))
        creature = bundle_root / "reader"
        _write(
            creature / "config.yaml",
            "name: reader\ntool_format: bracket\nsystem_prompt: x\n"
            "tools: [{name: clock, type: package}]\n"
            "input: {type: package, name: letters, options: {box: the hour}}\n"
            "output: {type: package, name: wall}\n"
            "triggers: [{type: package, name: knock, times: 3}]\n",
        )
        llm = ScriptedLLM(["[/clock][clock/]", "It is noon."])
        agent = await Agent.build(str(creature), llm=llm)
        await agent.run_forever()
        assert "the hour" in str(llm.call_log[0])
        assert "noon" in str(llm.call_log[1][-1])
        written = "".join(import_module("kit_mod.all").WRITTEN)
        assert "It is noon." in written
        assert "knock 3" in written

        _write(
            creature / "config.yaml",
            "name: reader\nsystem_prompt: x\ntools: [{name: clcok, type: package}]\n",
        )
        with pytest.raises(KTError, match="No installed package has a tool 'clcok'"):
            await Agent.build(str(creature), llm=llm)

    def test_editable_install_points_at_live_source(self, packages_dir, bundle_root):
        """``kt install -e <path>`` writes a ``.link`` pointer, not a copy.

        The editable path is what a package *author* uses: edits to the
        source must be visible through the resolver with no re-install.
        Mirrors ``install_package(..., editable=True)`` from
        ``studio.catalog.packages.install_package_op``.
        """
        src = _make_creature_bundle(bundle_root, "devpkg", creature_name="researcher")

        name = studio_packages.install_package_op(str(src), editable=True)
        assert name == "devpkg"
        # Editable install = a ``.link`` pointer file, NOT a copied dir.
        link_file = packages_dir / "devpkg.link"
        assert link_file.is_file()
        assert not (packages_dir / "devpkg").exists()
        assert read_link("devpkg") == src.resolve()
        # The resolver points straight at the live source tree.
        assert get_package_root("devpkg") == src.resolve()

        listed = list_packages()
        assert [p["name"] for p in listed] == ["devpkg"]
        assert listed[0]["editable"] is True
        assert Path(listed[0]["path"]) == src.resolve()

        # Edit the source — no re-install — and the change is live.
        sys_md = src / "creatures" / "researcher" / "system.md"
        sys_md.write_text("EDITED LIVE\n", encoding="utf-8")
        resolved = resolve_package_path("@devpkg/creatures/researcher")
        assert resolved == (src / "creatures" / "researcher").resolve()
        assert (resolved / "system.md").read_text(encoding="utf-8") == ("EDITED LIVE\n")

        # Uninstall removes the pointer; the source dir is untouched.
        assert uninstall_package("devpkg") is True
        assert not link_file.exists()
        assert src.is_dir()
        assert (src / "kohaku.yaml").is_file()
        assert get_package_root("devpkg") is None
        assert list_packages() == []

        # ---- install from a real git repo (the ``kt install <url>``
        # path). Build a local checkout whose directory name literally
        # ends in ``.git`` so ``install_package`` routes through
        # ``_install_from_git`` -> ``git clone``. ----
        import subprocess

        git_repo = bundle_root / "gitpkg.git"
        # Build the bundle content directly inside the .git-named dir.
        _write(
            git_repo / "kohaku.yaml",
            yaml.safe_dump(
                {"name": "gitpkg", "version": "1.0.0", "creatures": []},
                sort_keys=False,
            ),
        )
        (git_repo / "creatures").mkdir()
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        }
        for cmd in (
            ["git", "init", "-q"],
            ["git", "add", "-A"],
            ["git", "commit", "-q", "-m", "init"],
        ):
            subprocess.run(cmd, cwd=git_repo, check=True, env=env, capture_output=True)

        # The ``.git`` suffix routes install_package to the clone branch;
        # the repo name is the URL's last path component minus ``.git``.
        cloned_name = install_package(str(git_repo))
        # On a POSIX URL the name would be the bare ``gitpkg``; the
        # derivation splits on ``/`` so a Windows path keeps more — what
        # matters is the package installed and is keyed by that name.
        assert cloned_name.endswith("gitpkg")
        installed_git = get_package_root(cloned_name)
        assert installed_git is not None
        assert (installed_git / "kohaku.yaml").is_file()
        assert (installed_git / ".git").exists()  # a real clone, not a copy
        # Re-installing the same git URL pulls in place (the "already
        # exists" branch) — still resolves to the same package.
        assert install_package(str(git_repo)) == cloned_name
        assert uninstall_package(cloned_name) is True
        assert get_package_root(cloned_name) is None

        # ---- a source that is neither a git URL nor a local dir is a
        # hard ValueError, not a silent miss. ----
        with pytest.raises(ValueError, match="Cannot install from"):
            install_package(str(bundle_root / "does-not-exist-anywhere"))

    def test_reinstall_replaces_and_switches_layout(self, packages_dir, bundle_root):
        """Re-installing over an existing package replaces it cleanly.

        Covers three replace scenarios the install code explicitly
        handles: copy-over-copy (content fully replaced, no stale
        files), editable-over-copy (``.link`` replaces the dir), and
        copy-over-editable (dir replaces the ``.link``). This is the
        ``kt install`` idempotency contract.
        """
        # ---- v1: copy install ----
        src_v1 = _make_creature_bundle(
            bundle_root, "rolling", creature_name="swe", version="1.0.0"
        )
        # Add a file that should NOT survive a replacing re-install.
        _write(src_v1 / "creatures" / "swe" / "stale.txt", "v1-only\n")
        studio_packages.install_package_op(str(src_v1))
        installed = packages_dir / "rolling"
        assert (installed / "creatures" / "swe" / "stale.txt").is_file()
        assert _load_manifest(installed)["version"] == "1.0.0"

        # ---- v2: copy-over-copy from a different source dir ----
        v2_root = bundle_root / "v2"
        v2_root.mkdir()
        src_v2 = _make_creature_bundle(
            v2_root, "rolling", creature_name="swe", version="3.0.0"
        )
        studio_packages.install_package_op(str(src_v2))
        # Version bumped, and the stale file from v1 is GONE — the old
        # tree was torn down, not merged.
        assert _load_manifest(installed)["version"] == "3.0.0"
        assert not (installed / "creatures" / "swe" / "stale.txt").exists()
        assert [p["version"] for p in list_packages()] == ["3.0.0"]

        # ---- editable-over-copy: .link replaces the copied dir ----
        studio_packages.install_package_op(str(src_v2), editable=True)
        assert not (packages_dir / "rolling").exists()
        assert (packages_dir / "rolling.link").is_file()
        assert get_package_root("rolling") == src_v2.resolve()
        listed = list_packages()
        assert len(listed) == 1
        assert listed[0]["editable"] is True

        # ---- copy-over-editable: dir replaces the .link ----
        studio_packages.install_package_op(str(src_v2), editable=False)
        assert (packages_dir / "rolling").is_dir()
        assert not (packages_dir / "rolling.link").exists()
        assert read_link("rolling") is None
        listed = list_packages()
        assert len(listed) == 1
        assert listed[0]["editable"] is False
        # Still resolvable after all the layout churn.
        assert resolve_package_path("@rolling/creatures/swe").is_dir()

    def test_name_override_install_is_listable_under_its_name(
        self, packages_dir, bundle_root
    ):
        """A ``kt install --name X`` install must be discoverable as X.

        ``install_package(name_override=...)`` is the ``--name`` CLI flag
        (``install_package_op(..., name=...)``). It writes the package to
        ``packages/<name_override>/`` and returns ``name_override``, so
        every other read path — ``get_package_root``, ``resolve_package_path``,
        ``uninstall_package`` — keys on that name.

        Regression guard for B-packages-1 (FIXED): ``list_packages`` was
        the odd one out — it reported the manifest's ``name:`` field, so
        a ``--name``'d package showed up under the WRONG name (a
        duplicate of the un-renamed install) and was invisible to
        ``kt list`` / ``kt update <alias>``. The fix reports the
        install-dir name as the canonical ``name`` (keeping the bundle's
        self-declared name as ``manifest_name`` for display).
        """
        src = _make_creature_bundle(bundle_root, "rolling", creature_name="swe")

        first = studio_packages.install_package_op(str(src))
        assert first == "rolling"
        alias = studio_packages.install_package_op(str(src), name="rolling-alias")
        assert alias == "rolling-alias"

        # On disk both installs exist as separate directories.
        assert (packages_dir / "rolling").is_dir()
        assert (packages_dir / "rolling-alias").is_dir()
        # Resolution by override name works (keys on the dir name)...
        assert resolve_package_path("@rolling-alias/creatures/swe").is_dir()
        assert (
            get_package_root("rolling-alias")
            == (packages_dir / "rolling-alias").resolve()
        )

        # ...but `kt list` should also surface it under "rolling-alias".
        # It does NOT — it reports two packages both named "rolling".
        assert {p["name"] for p in list_packages()} == {
            "rolling",
            "rolling-alias",
        }

    def test_legacy_symlink_install_layout(self, packages_dir, bundle_root):
        """A legacy bare-symlink package dir is still listed / resolved.

        Modern editable installs use a ``.link`` pointer file, but
        ``locations.get_package_root`` and ``walk.list_packages`` still
        carry an explicit branch for the *old* layout: a bare symlink
        under ``PACKAGES_DIR`` pointing at the real checkout. This
        exercises that branch end-to-end. On Windows dev/CI the symlink
        ``os.symlink`` raises ``WinError 1314`` without
        ``SeCreateSymbolicLinkPrivilege`` — skip rather than fail.
        """
        src = _make_creature_bundle(bundle_root, "legacy", creature_name="swe")
        packages_dir.mkdir(parents=True, exist_ok=True)
        link = packages_dir / "legacy"
        try:
            link.symlink_to(src, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                pytest.skip("symlink creation needs SeCreateSymbolicLinkPrivilege")
            raise

        # list_packages flags the symlinked package as editable.
        listed = list_packages()
        assert [p["name"] for p in listed] == ["legacy"]
        assert listed[0]["editable"] is True
        assert Path(listed[0]["path"]) == src.resolve()

        # get_package_root follows the symlink to the real checkout.
        assert get_package_root("legacy") == src.resolve()
        # @pkg references resolve through the symlink.
        resolved = resolve_package_path("@legacy/creatures/swe")
        assert resolved == (src / "creatures" / "swe").resolve()
        assert (resolved / "config.yaml").is_file()

        # uninstall removes the symlink, leaving the real checkout intact.
        assert uninstall_package("legacy") is True
        assert not link.exists()
        assert src.is_dir()
        assert get_package_root("legacy") is None
        assert list_packages() == []
