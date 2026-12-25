"""What goes along with a recipe or a creature to another machine.

Fault: a config that names a file by a path of this computer is sent without it, and the
start there fails or, for a prompt, goes on without what the creature was told.
"""

import shutil
from pathlib import Path

import pytest

from kohakuterrarium.core.config.load import build_agent_config, load_agent_config
from kohakuterrarium.errors import ConfigNotFoundError
from kohakuterrarium.laboratory.bundle import DeployError
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.recipe.carried import carried_creature, carried_recipe


@pytest.fixture
def write(tmp_path):
    def _write(name: str, text: str) -> Path:
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file

    return _write


def _unpacked(carried, folder: Path) -> Path:
    for name, data in carried.files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    return folder / carried.path


def _plants(write) -> None:
    write(
        "here/creatures/moss/config.yaml",
        "name: moss\nbase_config: ../plant\nsystem_prompt_file: who.md\n"
        "tools: [{name: water, type: custom, module: ../../shared/water.py, class: W}]\n",
    )
    write("here/creatures/moss/who.md", "I am moss.")
    # ``creatures/...`` is looked for in the folders above.
    write(
        "here/creatures/plant/config.toml",
        'name = "plant"\nbase_config = "creatures/life"\nsystem_prompt_file = "p.md"\n',
    )
    write("here/creatures/plant/p.md", "I grow.")
    write("here/creatures/life/config.yaml", "name: life\nsystem_prompt: I live.\n")
    write("here/shared/water.py", "import can\nimport pump\n")
    write("here/shared/can.py", "")
    write("here/shared/pump/__init__.py", "")
    write("here/shared/secret.txt", "of nobody here")
    write("here/teams/notes.txt", "not of the recipe")


def test_a_recipe_is_whole_where_this_computer_is_not(write, tmp_path, monkeypatch):
    _plants(write)
    fern = write(
        "far/fern/config.json", '{"name": "fern", "system_prompt_file": "f.md"}'
    )
    write("far/fern/f.md", "I am fern.")
    fact = write("far/fact.md", "Rain on Monday.")
    monkeypatch.setenv("PLANTS", (tmp_path / "here" / "creatures").as_posix())
    write("here/teams/extra.md", "Be brief.")
    recipe = write(
        "here/teams/team.yaml",
        f"""terrarium:
  name: garden
  creatures:
    - {{name: 小苔, base_config: ../creatures/moss}}
    - name: fern
      config: "{fern.parent.as_posix()}"
      system_prompt_file: extra.md
      prompt_context_files: {{fact: "{fact.as_posix()}"}}
  root: {{name: lead, base_config: "${{PLANTS}}/plant"}}
""",
    )

    carried = carried_recipe(recipe)
    there = _unpacked(carried, tmp_path / "there")
    for folder in ("here", "far"):
        shutil.rmtree(tmp_path / folder)
    monkeypatch.delenv("PLANTS")

    team = load_terrarium_config(there)
    moss, fern, lead = (
        build_agent_config(one.config_data, one.base_dir)
        for one in (*team.creatures, team.root)
    )
    assert moss.name == "小苔"
    assert moss.system_prompt.split("\n\n") == ["I grow.", "I am moss."]
    assert (moss.agent_path / moss.tools[0].module).is_file()
    assert fern.system_prompt == "I am fern.\n\nBe brief."
    context = fern.agent_path / fern.prompt_context_files["fact"]
    assert context.read_text(encoding="utf-8") == "Rain on Monday."
    assert lead.system_prompt == "I grow."
    sent = {Path(name).name for name in carried.files}
    assert {"can.py", "__init__.py"} < sent
    assert not {"notes.txt", "secret.txt"} & sent


def test_a_creature_brings_what_it_builds_on(write, tmp_path):
    _plants(write)
    carried = carried_creature(tmp_path / "here" / "creatures" / "moss")
    there = _unpacked(carried, tmp_path / "there")
    shutil.rmtree(tmp_path / "here")
    assert "I grow." in load_agent_config(there).system_prompt


def test_an_installed_package_is_named_and_not_sent(write):
    recipe = write(
        "team.yaml", "creatures: [{name: a, base_config: '@garden/creatures/a'}]\n"
    )
    carried = carried_recipe(recipe)
    assert carried.packages == {"garden"} and list(carried.files) == ["team.yaml"]


def test_what_cannot_go_along_is_named(write, tmp_path):
    lost = write("lost.yaml", "creatures: [{name: a, base_config: ../nobody}]\n")
    with pytest.raises(ConfigNotFoundError, match=r"\.\./nobody"):
        carried_recipe(lost)
    write("a/config.yaml", "name: a\n")
    (tmp_path / "a" / "film.mp4").write_bytes(bytes(2_000_000))
    recipe = write("team.yaml", "creatures: [{name: a, base_config: ./a}]\n")
    with pytest.raises(DeployError, match=r"film\.mp4 is larger than"):
        carried_recipe(recipe)


def test_what_a_variable_holds_stays_here_when_it_names_no_file(write, monkeypatch):
    monkeypatch.setenv("GARDEN_KEY", "s3cret")
    write("a/config.yaml", "name: a\nsystem_prompt_file: ${GARDEN_KEY}\n")
    recipe = write(
        "team.yaml",
        "creatures: [{name: a, base_config: ./a, system_prompt: '${GARDEN_KEY}'}]\n",
    )
    assert b"s3cret" not in b"".join(carried_recipe(recipe).files.values())
