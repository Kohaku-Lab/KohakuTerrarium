"""What the pages show works as it stands: their Python runs from the top of a page to its
end, their creatures, teams and package manifests are built."""

import asyncio
import shutil
import sys
import traceback
import warnings
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

from kohakuterrarium import validate
from kohakuterrarium.packages.locations import write_link
from kohakuterrarium.packages.manifest import manifest_notes
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.packages.kt_biome import find_kt_biome_source
from tests.helpers.pages import ROOT, Piece, Reader, pieces

LONGEST = 30
# Its files are one package: test_first_package.py.
FIRST_PACKAGE = ROOT / "docs/en/tutorials/first-package.md"
RUN = ("python", "yaml", "yml")
# Keys that only the config of a creature, or the manifest of a package, has at its top.
OF_A_CREATURE = {
    *("base_config", "controller", "input", "output", "subagents", "termination"),
    *("compact", "history", "startup_trigger", "tool_format", "tools", "triggers"),
    *("plugins", "system_prompt", "system_prompt_file", "mcp_servers", "memory"),
    *("spawn", "skills", "no_inherit", "disable_provider_tools", "skill_discovery"),
    *("max_iterations", "output_wiring", "session_key", "fork_enabled"),
}
OF_A_PACKAGE = {
    *("creatures", "terrariums", "llm_backends", "llm_presets", "io", "chat_apps"),
    *("python_dependencies", "contributes", "framework", "stickers", "user_commands"),
}


def _pages() -> Iterator[Path]:
    found = [*(ROOT / "docs/en").rglob("*.md"), *(ROOT / "examples").rglob("README.md")]
    for page in [ROOT / "README.md", *sorted(found)]:
        left_out = page.name.startswith("release-notes") or page == FIRST_PACKAGE
        if not left_out and any(True for _ in pieces(page, *RUN)):
            yield page


@pytest.fixture
def reader(tmp_path, monkeypatch) -> Reader:
    """A reader with kt-biome installed and a model that answers whatever is asked."""
    kt_biome = find_kt_biome_source()
    if kt_biome is None:
        pytest.skip("kt-biome is not installed here")
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    (tmp_path / "config/packages").mkdir(parents=True)
    write_link("kt-biome", kt_biome)
    folder = tmp_path / "work"
    folder.mkdir()
    monkeypatch.chdir(folder)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    install_llm_seam(monkeypatch, _model)
    return Reader(folder)


def _model() -> ScriptedLLM:
    label = {"channel": "drafts", "message": "Fern: loves shade."}
    forms = [
        ScriptEntry(calls=[("send_channel", label)], match="Send it to #drafts"),
        ScriptEntry('"code"', match='"prose"'),
        ScriptEntry('{"names": ["a.py"]}', match='"names"'),
        ScriptEntry('["a.py"]', match='"array"'),
    ]
    return ScriptedLLM(
        [*forms, *(ScriptEntry("APPROVED.", match="") for _ in range(60))]
    )


@pytest.mark.parametrize(
    "page", list(_pages()), ids=lambda page: page.relative_to(ROOT).as_posix()
)
async def test_what_a_page_shows_works(page: Path, reader: Reader) -> None:
    wrong = []
    manifest = find_kt_biome_source() / "kohaku.yaml"
    installed = _numbers(yaml.safe_load(manifest.read_text("utf-8"))["version"])
    for number, piece in enumerate(pieces(page)):
        if piece.file:
            reader.keep(piece)
        if piece.not_run or piece.language not in RUN:
            continue
        if _numbers(piece.needs) > installed:
            warnings.warn(f"{piece.where} is left out: needs kt-biome {piece.needs}")
            continue
        try:
            async with asyncio.timeout(LONGEST):
                if piece.language == "python":
                    await reader.python(piece)
                else:
                    await _build(piece, reader.folder / f"piece-{number}")
        except Exception as e:
            lines = traceback.extract_tb(e.__traceback__)
            at = [line.lineno for line in lines if line.filename == piece.where]
            line = f", line {at[-1]}" if at else ""
            wrong.append(f"{piece.where}{line}: {type(e).__name__}: {e}")
    assert not wrong, "\n\n".join(wrong)


def _numbers(version: str) -> list[int]:
    return [int(part) for part in version.split(".") if part.isdigit()]


async def _build(piece: Piece, folder: Path) -> None:
    """Build what each document of the block describes; other files are left alone."""
    for config in yaml.safe_load_all(piece.text):
        folder = folder.with_name(folder.name + "x")
        if not isinstance(config, dict) or "versions" in config:  # the marketplace's
            continue
        folder.mkdir()
        if "terrarium" in config:
            # What the page had its reader write stands beside the recipe.
            for own in folder.parent.glob("*.py"):
                shutil.copy(own, folder)
            _write(folder / "terrarium.yaml", config)
            report = await validate.terrarium(folder, llm_binding=_model())
            notes = report.warnings
        elif piece.file.endswith("kohaku.yaml") or (
            OF_A_PACKAGE & set(config) and "base_config" not in config
        ):
            _write(folder / "kohaku.yaml", {"name": "a-pack", **config})
            notes = manifest_notes(folder)
        elif OF_A_CREATURE & set(config):
            whole = {"name": "a-creature", "system_prompt": "Be brief.", **config}
            _write(folder / "config.yaml", _without_own_files(whole))
            report = await asyncio.to_thread(
                validate.creature, folder, llm_binding=_model()
            )
            notes = report.warnings
        else:
            continue
        unknown = [note for note in notes if "KT does not know" in note]
        assert not unknown, "\n".join(unknown)


def _without_own_files(config: dict) -> dict:
    """``config`` without the entries whose Python file the reader has to write."""

    def own(entry: object) -> bool:
        return isinstance(entry, dict) and entry.get("type") == "custom"

    return {
        key: (
            [one for one in value if not own(one) or "module" not in one]
            if isinstance(value, list)
            else value
        )
        for key, value in config.items()
        if not (own(value) and "module" in value)
    }


def _write(path: Path, config: dict) -> None:
    path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
