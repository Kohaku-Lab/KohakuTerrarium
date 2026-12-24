"""What kohaku.yaml says about the modules of a folder, and what is written into it."""

import pytest

from kohakuterrarium.studio.editors.workspace import manifest as wm
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.editors.yaml.manifest import load_manifest

KINDS = ("tools", "subagents", "triggers", "plugins", "inputs", "outputs")


def _module(root, dotted: str, text: str = "x = 1\n"):
    path = root.joinpath(*dotted.split(".")).with_suffix(".py")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "module, found",
    [
        ("pkg.mod", True),
        ("no.such.module", False),
        ("..outside", False),
        ("../outside", False),
        ("", False),
        (None, False),
        (123, False),
    ],
)
def test_a_module_is_a_file_inside_the_folder(tmp_path, module, found):
    root = tmp_path / "ws"
    path = _module(root, "pkg.mod")
    _module(tmp_path, "outside")
    assert wm.resolve_manifest_path(root, module) == (path.resolve() if found else None)


@pytest.mark.parametrize("file", [None, "kohaku.yaml", "kohaku.yml"])
def test_a_module_is_entered_once_and_the_rest_stays(tmp_path, file):
    if file:
        (tmp_path / file).write_text("# mine\nname: ws\ntools: []\n")
    path = _module(tmp_path, "modules.tools.x", "class XTool: pass\n")
    told = [
        wm.sync_manifest_entry(tmp_path, "tools", "x", path, KINDS)["added"]
        for _ in range(2)
    ]
    assert told == [True, False]
    [written] = tmp_path.glob("kohaku.y*ml")
    assert written.name == (file or "kohaku.yaml")
    [entry] = load_manifest(written)["tools"]
    assert dict(entry) == {
        "name": "x",
        "module": "modules.tools.x",
        "class": "XTool",
    }
    if file:
        assert written.read_text().startswith("# mine\nname: ws\n")
    with pytest.raises(ValueError):
        wm.sync_manifest_entry(tmp_path, "ghost-kind", "x", path, KINDS)


def test_an_input_and_an_output_of_one_name_are_two_modules(tmp_path):
    (tmp_path / "kohaku.yaml").write_text(
        "io:\n  - {name: shared, class: SharedInput, module: io.shared_in}\n"
    )
    source = _module(tmp_path, "io.shared_in", "class SharedInput: ...\n")
    workspace = LocalWorkspace.open(tmp_path)

    def file_of(kind):
        folder = workspace.module_kind_dir(kind)
        return wm.find_module_file(tmp_path, folder, kind, "shared", workspace)

    assert (file_of("inputs"), file_of("outputs")) == (source.resolve(), None)
    output = _module(tmp_path, "io.shared_out", "class SharedOutput: ...\n")
    added = wm.sync_manifest_entry(tmp_path, "outputs", "shared", output, KINDS)
    assert added["added"] is True
    assert (file_of("inputs"), file_of("outputs")) == (
        source.resolve(),
        output.resolve(),
    )


@pytest.mark.parametrize(
    "text, schema",
    [
        (None, None),
        ("not json", None),
        ('{"not": "list"}', None),
        ('[{"name": "k"}]', [{"name": "k"}]),
    ],
)
def test_the_options_beside_a_plugin(tmp_path, text, schema):
    if text is not None:
        (tmp_path / "x.schema.json").write_text(text)
    assert wm.read_sidecar_schema(tmp_path / "x.py") == schema


def test_a_creature_that_cannot_be_loaded_says_why(tmp_path):
    (tmp_path / "config.yaml").write_text("name: x\ntools: 7\n")
    assert wm.compute_effective(tmp_path, {})["error"]
