"""Making, copying and saving creatures and modules: what the files say then."""

import pytest
import yaml

from kohakuterrarium.studio.editors import creatures_crud, modules_crud
from kohakuterrarium.studio.editors.codegen import plugin as codegen_plugin
from kohakuterrarium.studio.editors.starters import UnknownStarterError
from kohakuterrarium.studio.editors.yaml.creature import load_creature_file


def test_a_new_creature_has_what_its_starter_and_its_maker_say(tmp_path):
    out = creatures_crud.scaffold_creature(
        tmp_path,
        "dev",
        None,
        starter="coder",
        description="Writes code",
        purpose="Maintains the docs site.",
        model="claude-opus",
    )
    config = load_creature_file(out / "config.yaml")
    assert {"read", "write", "edit", "bash"} <= {t["name"] for t in config["tools"]}
    assert config["subagents"] == [{"name": "explore"}]
    assert config["controller"] == {"llm": "claude-opus"}
    assert config["description"] == "Writes code"
    prompt = (out / "prompts" / "system.md").read_text(encoding="utf-8")
    assert prompt.startswith("# dev\n") and "Maintains the docs site." in prompt
    # Another of that name takes neither the place nor the words of this one.
    with pytest.raises(FileExistsError):
        creatures_crud.scaffold_creature(tmp_path, "dev", None)
    assert (out / "prompts" / "system.md").read_text(encoding="utf-8") == prompt


def test_one_that_extends_another_inherits_instead_of_taking_the_default_starter():
    files = creatures_crud.render_creature(
        "kid", "@kt-biome/creatures/general", purpose="Terse."
    )
    config = yaml.safe_load(files["config.yaml"])
    assert config["base_config"] == "@kt-biome/creatures/general"
    assert config["tools"] == [] and "controller" not in config
    assert files["prompts/system.md"] == "# kid\n\nTerse.\n"


@pytest.mark.parametrize(
    "make",
    [
        lambda root: creatures_crud.scaffold_creature(root, "x", None, starter="nope"),
        lambda root: modules_crud.scaffold_module(root / "tools", "tools", "x", "nope"),
    ],
)
def test_an_unknown_starter_writes_nothing(tmp_path, make):
    with pytest.raises(UnknownStarterError):
        make(tmp_path)
    assert list(tmp_path.iterdir()) == []


class TestForkCreature:
    def _source(self, tmp_path):
        base = tmp_path / "pkg" / "creatures" / "general"
        base.mkdir(parents=True)
        (base / "config.yaml").write_text("name: general\n", encoding="utf-8")
        src = tmp_path / "pkg" / "creatures" / "swe"
        (src / "prompts").mkdir(parents=True)
        (src / "config.yaml").write_text(
            "# the swe creature\nname: swe\nbase_config: ../general\n", encoding="utf-8"
        )
        (src / "prompts" / "system.md").write_text("You code.", encoding="utf-8")
        (src / "__pycache__").mkdir()
        (src / "__pycache__" / "x.pyc").write_bytes(b"\0")
        return src, base

    def test_copies_renames_and_makes_a_relative_base_absolute(self, tmp_path):
        src, base = self._source(tmp_path)
        out = creatures_crud.fork_creature(tmp_path / "ws" / "creatures", "mine", src)
        config = load_creature_file(out / "config.yaml")
        assert config["name"] == "mine"
        assert config["base_config"] == str(base.resolve())
        assert (out / "config.yaml").read_text(encoding="utf-8").startswith("# the swe")
        prompt = out / "prompts" / "system.md"
        assert prompt.read_text(encoding="utf-8") == "You code."
        assert not (out / "__pycache__").exists()
        assert load_creature_file(src / "config.yaml")["name"] == "swe"

    def test_refuses_an_existing_name_a_missing_source_and_a_non_creature(
        self, tmp_path
    ):
        src, _ = self._source(tmp_path)
        creatures, empty = tmp_path / "ws" / "creatures", tmp_path / "empty"
        (creatures / "taken").mkdir(parents=True)
        empty.mkdir()
        with pytest.raises(FileExistsError):
            creatures_crud.fork_creature(creatures, "taken", src)
        for source in (tmp_path / "nowhere", empty):
            with pytest.raises(FileNotFoundError):
                creatures_crud.fork_creature(creatures, "new", source)
        assert not (creatures / "new").exists()


def test_a_plugin_has_its_options_beside_it_and_a_save_keeps_its_imports(tmp_path):
    path = modules_crud.scaffold_module(tmp_path, "plugins", "guard", "tool_guard")
    options = (tmp_path / "guard.schema.json").read_text(encoding="utf-8")
    assert '"blocked_tools"' in options
    form = codegen_plugin.parse_back(path.read_text(encoding="utf-8"))["form"]
    modules_crud.save_module(
        "plugins",
        "guard",
        {"mode": "simple", "form": {**form, "priority": 5}},
        existing_path=path,
        fallback_path=path,
    )
    source = path.read_text(encoding="utf-8")
    assert "priority = 5" in source
    # What only the body of its hook uses.
    assert "import BasePlugin, PluginBlockError\n" in source
    compile(source, "guard.py", "exec")
