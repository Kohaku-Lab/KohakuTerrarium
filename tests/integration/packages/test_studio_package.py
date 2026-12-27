"""Parts of a Studio workspace become a package that works on another computer."""

import shutil
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium import validate
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.packages.install import install_package
from kohakuterrarium.packages.manifest import manifest_notes
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.packages.git_tree import Tree

ADDRESS = "https://git.example/garden"
TOOL = """
from stock import PLANTS

from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class {cls}(BaseTool):
    tool_name = "{name}"
    description = "Works with plants."

    async def _execute(self, args, **kwargs):
        return ToolResult(output=str(PLANTS))
"""
FILES = {
    "modules/tools/reserve.py": TOOL.format(cls="ReserveTool", name="reserve"),
    "modules/tools/reserve.schema.json": '{"type": "object"}',
    "modules/tools/stock.py": "PLANTS = ['fern', 'moss']\n",
    "modules/tools/water.py": TOOL.format(cls="WaterTool", name="water").replace(
        "from stock", "from modules.tools.stock"
    ),
    "modules/tools/unused.py": TOOL.format(cls="UnusedTool", name="unused"),
    "creatures/seller/prompts/system.md": "You sell plants. Ask {ref}/creatures/clerk.\n",
    "creatures/secret/config.yaml": "name: secret\n",
}


def _write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def _workspace(root: Path, ref: str) -> None:
    """A clerk built on a seller, each with a tool; ``ref`` is how configs name files."""
    seller = {
        "name": "seller",
        "system_prompt_file": "prompts/system.md",
        "tools": [
            {
                "name": "reserve",
                "type": "custom",
                "module": f"{ref}/modules/tools/reserve.py",
                "class": "ReserveTool",
            }
        ],
    }
    clerk = {
        "name": "clerk",
        "base_config": f"{ref}/creatures/seller",
        "tools": [
            {"name": "water", "type": "package"},
            {"name": "dig", "type": "package"},
        ],
    }
    water = {"name": "water", "module": "modules.tools.water", "class": "WaterTool"}
    manifest = {"name": root.name, "tools": [water]}
    if ref == "@":
        manifest["name"] = "local"
    _write(
        root,
        {
            **{name: text.replace("{ref}", ref) for name, text in FILES.items()},
            "creatures/seller/config.yaml": yaml.safe_dump(seller),
            "creatures/clerk/config.yaml": yaml.safe_dump(clerk),
            "kohaku.yaml": yaml.safe_dump(manifest),
        },
    )


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "here"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setattr(sys, "path", [*sys.path])
    for name in [*sys.modules]:
        if name.split(".")[0] in ("modules", "garden_kit"):
            monkeypatch.delitem(sys.modules, name)
    catalog_deps.set_workspace(None)
    set_service(None)
    garden = tmp_path / "garden"
    dig = {"name": "dig", "module": "garden_kit", "class": "DigTool"}
    _write(
        garden,
        {
            "kohaku.yaml": yaml.safe_dump({"name": "garden", "tools": [dig]}),
            "garden_kit.py": TOOL.format(cls="DigTool", name="dig").replace(
                "from stock import PLANTS", "PLANTS = []"
            ),
        },
    )
    install_package(str(garden))
    with TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)
    catalog_deps.set_workspace(None)


@pytest.mark.parametrize("kind", ["local project", "plain folder"])
def test_a_package_takes_what_its_creature_uses(client, tmp_path, monkeypatch, kind):
    """The creature it is built on, tools by file and by name, the file one imports; not
    what is not used, and another package it needs comes along where
    KT knows an address of it, or is named as needed."""
    path, folder = "@", tmp_path / "here" / "project"
    if kind == "plain folder":
        folder = tmp_path / "mine"
        path = str(folder)
        garden = Tree(tmp_path / "garden")
        garden.commit()
        # An address that Git finds here.
        git = f'[url "{garden.root.as_uri()}"]\n\tinsteadOf = {ADDRESS}\n'
        (tmp_path / "gitconfig").write_text(git, encoding="utf-8")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
        install_package(ADDRESS)
    _workspace(folder, "@" if path == "@" else folder.as_posix())
    client.post("/api/studio/workspace/open", json={"path": path}).raise_for_status()

    def make(name: str, parts: list[str]):
        body = {"name": name, "folder": str(tmp_path / "out"), "parts": parts}
        return client.post("/api/studio/workspace/package", json=body)

    answer = make("plant-shop", ["creatures/clerk"])
    assert answer.status_code == 201, answer.text
    known = kind == "plain folder"
    assert answer.json()["brings" if known else "needs"] == ["garden"]
    assert answer.json()["needs" if known else "brings"] == []
    made = Path(answer.json()["root"])
    files = {f.relative_to(made).as_posix() for f in made.rglob("*") if f.is_file()}
    assert files == {
        "README.md",
        "kohaku.yaml",
        "creatures/clerk/config.yaml",
        "creatures/seller/config.yaml",
        "creatures/seller/prompts/system.md",
        "modules/tools/reserve.py",
        "modules/tools/reserve.schema.json",
        "modules/tools/stock.py",
        "modules/tools/water.py",
    }
    assert ("garden" in (made / "README.md").read_text("utf-8")) is not known
    if path == "@":
        prompt = (made / "creatures/seller/prompts/system.md").read_text("utf-8")
        assert "@plant-shop/creatures/clerk" in prompt
        assert manifest_notes(folder) and not manifest_notes(made)

    assert make("plant-shop", ["creatures/clerk"]).status_code == 409
    assert make("Plant Shop", ["creatures/clerk"]).status_code == 400
    assert make("other", ["creatures/nobody"]).status_code == 404
    assert make("other", ["../garden"]).status_code == 400
    assert not (tmp_path / "out" / "other").exists()

    # On the other computer nothing of the first workspace is left.
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "there"))
    shutil.move(folder, tmp_path / "gone")
    install_package(str(made))
    if not known:
        install_package(str(tmp_path / "garden"))
    report = validate.creature(
        "@plant-shop/creatures/clerk", llm_binding=ScriptedLLM(["ok"])
    )
    assert {"reserve", "water", "dig"} <= set(report.tools) and not report.warnings


def test_the_creature_list_of_a_manifest_stays_true(client, tmp_path):
    root = tmp_path / "mine"
    manifest = "name: mine\ncreatures:\n  - name: old  # the first\n"
    _write(root, {"kohaku.yaml": manifest, "creatures/old/config.yaml": "name: old\n"})
    client.post("/api/studio/workspace/open", json={"path": str(root)})

    def listed() -> list[str]:
        text = (root / "kohaku.yaml").read_text("utf-8")
        return [entry["name"] for entry in yaml.safe_load(text)["creatures"]]

    client.post("/api/studio/creatures", json={"name": "new"}).raise_for_status()
    assert listed() == ["old", "new"]
    client.delete(
        "/api/studio/creatures/old", params={"confirm": True}
    ).raise_for_status()
    assert listed() == ["new"]
