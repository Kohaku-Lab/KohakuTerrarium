"""Wiring a module file into creature configs, from both ends."""

import pytest
from ruamel.yaml.comments import CommentedMap

from kohakuterrarium.packages import locations as loc_mod
from kohakuterrarium.studio.catalog.packages.scan import invalidate_scan_caches
from kohakuterrarium.studio.editors import wiring
from kohakuterrarium.studio.editors.modules_crud import render_module
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
    monkeypatch.setattr(loc_mod, "PROJECT_DIR", None)
    invalidate_scan_caches()
    root = loc_mod.ensure_local_project()
    yield LocalWorkspace.open(root)
    invalidate_scan_caches()


@pytest.mark.parametrize(
    "source, name",
    [
        ("X = 1\nclass A: ...\nCFG = mod.SubAgentConfig(name='a')\n", "CFG"),
        (render_module("subagents", "my-helper", None), "MY_HELPER_CONFIG"),
        ("X = 1\n", None),
        ("def (", None),
    ],
)
def test_the_name_a_sub_agent_is_loaded_by(source, name):
    assert wiring.config_var_of(source) == name


class TestPureEdits:
    @pytest.fixture
    def place(self, tmp_path):
        """The folder of a creature, and the file of a module."""
        creature_dir = tmp_path / "creatures" / "c"
        creature_dir.mkdir(parents=True)
        target = tmp_path / "modules" / "tools" / "t.py"
        target.parent.mkdir(parents=True)
        target.write_text("x = 1\n", encoding="utf-8")
        return creature_dir, target.resolve()

    def test_list_kinds_plug_once_and_match_any_spelling(self, place):
        creature_dir, target = place
        config = CommentedMap({"tools": [{"name": "read"}]})
        relative = {"name": "t", "type": "custom", "module": "../../modules/tools/t.py"}
        config["tools"].append(relative)
        assert wiring.uses(config, "tools", target, creature_dir)
        entry = {"name": "t", "type": "custom", "module": str(target), "class": "T"}
        assert not wiring.plug(config, "tools", "t", entry, target, creature_dir)
        assert wiring.unplug(config, "tools", target, creature_dir)
        assert config["tools"] == [{"name": "read"}]
        assert not wiring.unplug(config, "tools", target, creature_dir)
        assert wiring.plug(config, "tools", "t", entry, target, creature_dir)
        assert config["tools"][-1]["module"] == str(target)
        config["tools"] = None
        assert wiring.plug(config, "tools", "t", entry, target, creature_dir)

    def test_input_replaces_and_unplugs_back_to_the_default(self, place):
        creature_dir, target = place
        config = CommentedMap({"input": {"type": "cli"}})
        entry = {"type": "custom", "module": str(target), "class": "I"}
        assert wiring.plug(config, "inputs", "i", entry, target, creature_dir)
        assert config["input"]["class"] == "I"
        assert wiring.unplug(config, "inputs", target, creature_dir)
        assert "input" not in config
        assert not wiring.unplug(config, "inputs", target, creature_dir)

    def test_output_joins_named_outputs_and_unplugs_from_either_slot(self, place):
        creature_dir, target = place
        config = CommentedMap({"output": {"type": "stdout"}})
        entry = {"type": "custom", "module": str(target), "class": "O"}
        assert wiring.plug(config, "outputs", "log", entry, target, creature_dir)
        assert config["output"]["type"] == "stdout"
        assert config["output"]["named_outputs"]["log"]["class"] == "O"
        assert not wiring.plug(config, "outputs", "log", entry, target, creature_dir)
        assert wiring.unplug(config, "outputs", target, creature_dir)
        assert config["output"] == {"type": "stdout"}
        config["output"] = CommentedMap({**entry, "controller_direct": True})
        assert wiring.uses(config, "outputs", target, creature_dir)
        assert wiring.unplug(config, "outputs", target, creature_dir)
        assert config["output"] == {"controller_direct": True}
        empty = CommentedMap()
        assert wiring.plug(empty, "outputs", "log", entry, target, creature_dir)

    def test_package_typed_and_unresolvable_entries_never_match(self, place):
        creature_dir, target = place
        config = CommentedMap(
            {
                "plugins": [
                    {"name": "p", "type": "package", "module": str(target)},
                    {"name": "q", "type": "custom", "module": "@ghost/x.py"},
                    "bare-name",
                ]
            }
        )
        assert not wiring.uses(config, "plugins", target, creature_dir)
        assert not wiring.unplug(config, "plugins", target, creature_dir)


class TestWorkspace:
    @pytest.mark.parametrize("where", ["project", "plain folder"])
    def test_plug_from_the_module_end_and_read_back_from_both(
        self, project, tmp_path, where
    ):
        ws, ref = project, "@/modules/tools/echo.py"
        if where == "plain folder":
            (tmp_path / "plain").mkdir()
            ws = LocalWorkspace.open(tmp_path / "plain")
            ref = str((ws.modules_dir / "tools" / "echo.py").resolve())
        for name in ("alpha", "beta"):
            ws.scaffold_creature(name, None)
        config = ws.creatures_dir / "alpha" / "config.yaml"
        config.write_text("# keep me\n" + config.read_text("utf-8"), encoding="utf-8")
        ws.scaffold_module("tools", "echo", None, ["alpha"])
        info = ws.module_wiring("tools", "echo")
        assert (info["ref"], info["entry"]["module"]) == (ref, ref)
        assert info["entry"]["class"] == "EchoTool"
        assert ws.module_users("tools", "echo") == ["alpha"]
        assert ws.load_creature("alpha")["config"]["tools"] == [info["entry"]]
        assert config.read_text(encoding="utf-8").startswith("# keep me\n")

        assert ws.plug_module("tools", "echo", ["alpha", "beta"]) == ["beta"]
        [echo] = [
            one for one in ws.summary()["modules"]["tools"] if one["name"] == "echo"
        ]
        assert echo["users"] == ["alpha", "beta"]
        assert ws.unplug_module("tools", "echo", ["alpha"]) == ["alpha"]
        assert ws.module_users("tools", "echo") == ["beta"]

    def test_unknown_creatures_are_refused_before_anything_is_written(self, project):
        project.scaffold_creature("alpha", None)
        with pytest.raises(FileNotFoundError, match="ghost"):
            project.scaffold_module("tools", "echo", None, ["alpha", "ghost"])
        assert not (project.modules_dir / "tools" / "echo.py").exists()
        project.scaffold_module("tools", "echo", None)
        with pytest.raises(FileNotFoundError, match="ghost"):
            project.plug_module("tools", "echo", ["ghost"])

    def test_a_package_style_workspace_lists_its_manifest_modules_and_terrariums(
        self, tmp_path
    ):
        root = tmp_path / "pkg"
        (root / "pkg_mod" / "plugins").mkdir(parents=True)
        (root / "pkg_mod" / "io").mkdir(parents=True)
        (root / "pkg_mod" / "plugins" / "guard.py").write_text(
            "from kohakuterrarium.modules.plugin.base import BasePlugin\n"
            "class GuardPlugin(BasePlugin):\n    name = 'guard'\n",
            encoding="utf-8",
        )
        (root / "pkg_mod" / "io" / "chat.py").write_text(
            "class ChatInput:\n    pass\nclass ChatOutput:\n    pass\n",
            encoding="utf-8",
        )
        (root / "kohaku.yaml").write_text(
            "name: pkg\n"
            "plugins:\n  - {name: guard, module: pkg_mod.plugins.guard, class: GuardPlugin}\n"
            "io:\n"
            "  - {name: chat_input, module: pkg_mod.io.chat, class: ChatInput}\n"
            "  - {name: chat_output, module: pkg_mod.io.chat, class: ChatOutput}\n"
            "terrariums:\n  - {name: team, path: terrariums/team, description: Two of them}\n"
            "creatures:\n  - {name: named, path: creatures/named, description: Named one}\n",
            encoding="utf-8",
        )
        for name, plugins in {
            "dotted": "  - {name: guard, type: package, module: pkg_mod.plugins.guard}\n",
            "named": "  - name: guard\n",
            "builtin": "  - {name: guard, type: builtin}\n",
        }.items():
            (root / "creatures" / name).mkdir(parents=True)
            (root / "creatures" / name / "config.yaml").write_text(
                f"name: {name}\nplugins:\n{plugins}", encoding="utf-8"
            )
        (root / "terrariums" / "team").mkdir(parents=True)
        (root / "terrariums" / "team" / "terrarium.yaml").write_text(
            "terrarium:\n  name: team\n  creatures:\n    - {name: a}\n    - {name: b}\n",
            encoding="utf-8",
        )
        ws = LocalWorkspace.open(root)
        summary = ws.summary()

        described = {c["name"]: c["description"] for c in summary["creatures"]}
        assert described == {"builtin": "", "dotted": "", "named": "Named one"}
        [guard] = [m for m in summary["modules"]["plugins"] if m["name"] == "guard"]
        assert guard["source"] == "workspace-manifest" and guard["editable"] is True
        assert guard["users"] == ["dotted", "named"]
        [team] = summary["terrariums"]
        folder = str((root / "terrariums" / "team").resolve())
        assert (team["name"], team["path"], team["ref"]) == ("team", folder, folder)
        assert (team["description"], team["creatures"]) == ("Two of them", 2)
        out = ws.module_wiring("outputs", "chat_output")
        assert out["entry"]["class"] == "ChatOutput" and out["name"] == "chat_output"

        assert ws.unplug_module("plugins", "guard", ["dotted", "named", "builtin"]) == [
            "dotted",
            "named",
        ]
        builtin = ws.load_creature("builtin")["config"]["plugins"]
        assert builtin == [{"name": "guard", "type": "builtin"}]
        assert ws.module_users("plugins", "guard") == []
        assert ws.plug_module("plugins", "guard", ["dotted"]) == ["dotted"]
        assert ws.module_users("plugins", "guard") == ["dotted"]
