"""What a creature of a limited account names in a folder closed to it stays unread.

The account writes its own files, so a config can name anything. Each row of
``SOURCES`` is opened in Studio and started; every file that Python opens meanwhile is
watched. A trusted account with the same creature shows that the row would read it.
"""

import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.unit.api.auth.test_account_kinds import (
    ANN,
    CONFIG,
    TESS,
    _app,
    _as,
    host,  # noqa: F401
)

SECRET = "the words of a closed folder"
SOURCES = {
    "base_config": "base_config: '{closed}/base'",
    "base_config_beside": "base_config: '{up}/closed/base'",
    "its_prompt": "system_prompt_file: '{closed}/secret.md'",
    "its_prompt_beside": "system_prompt_file: '{up}/closed/secret.md'",
    "a_prompt_chain": "_prompt_chain: ['{closed}/secret.md']",
    "included": "system_prompt_file: prompts/include.md",
    "imported": "system_prompt_file: prompts/import.md",
    "a_context_file": (
        "system_prompt_file: prompts/context.md\n"
        "prompt_context_files: {{told: '{closed}/secret.md'}}"
    ),
    "a_tool": "tools: [{{name: t, type: custom, module: '{closed}/part.py', class: T}}]",
    "a_plugin": (
        "plugins: [{{name: p, type: custom, module: '{closed}/part.py', class: P}}]"
    ),
    "a_member": "",
    "notes": "memory: {{folder: '{closed}/notes'}}",
}
PART = """
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import BaseTool
class T(BaseTool):
    tool_name = "t"
    description = "Look."
    async def _execute(self, args, **kwargs): ...
class P(BasePlugin):
    name = "p"
"""

_watched: list[tuple[Path, list[str]]] = []


def _saw(event: str, args: tuple) -> None:
    if not _watched or event != "open" or not isinstance(args[0], str):
        return
    for folder, opened in _watched:
        if Path(args[0]).resolve().is_relative_to(folder):
            opened.append(args[0])


sys.addaudithook(_saw)


@contextmanager
def _files_opened_in(folder: Path):
    entry = (folder.resolve(), [])
    _watched.append(entry)
    try:
        yield entry[1]
    finally:
        _watched.remove(entry)


@pytest.mark.parametrize("source", SOURCES)
def test_it_is_not_read_when_opened_or_started(host, tmp_path, source):  # noqa: F811
    closed = host.closed
    (closed / "base").mkdir()
    (closed / "base" / "config.yaml").write_text(
        f"name: base\nsystem_prompt: {SECRET}\ndescription: {SECRET}\n", "utf-8"
    )
    (closed / "secret.md").write_text(SECRET, "utf-8")
    (closed / "part.py").write_text(PART, "utf-8")
    (closed / "notes").mkdir()
    (closed / "notes" / "MEMORY.md").write_text(f"- {SECRET}\n", "utf-8")
    app = _app()

    def opened_and_started(user: int) -> tuple[list[str], str]:
        client = _as(app, user)
        project = Path(
            client.post("/api/studio/workspace/open", json={"path": "@"}).json()["root"]
        )
        folder = project / "creatures" / "probe"
        (folder / "prompts").mkdir(parents=True)
        up = "/".join([".."] * len(folder.relative_to(tmp_path).parts))
        line = SOURCES[source].format(closed=closed.as_posix(), up=up)
        base = CONFIG.replace("system_prompt: hi\n", "") if "prompt" in line else CONFIG
        (folder / "config.yaml").write_text(base + line + "\n", "utf-8")
        secret = (closed / "secret.md").as_posix()
        for name, text in (
            ("include", "{% include '" + secret + "' %}"),
            ("import", "{% import '" + secret + "' as told %}{{ told }}"),
            ("context", "{{ told }}"),
        ):
            (folder / "prompts" / f"{name}.md").write_text(text, "utf-8")
        kind = "creature"
        if source == "a_member":
            kind, folder = "terrarium", project / "terrariums" / "crew"
            folder.mkdir(parents=True)
            (folder / "terrarium.yaml").write_text(
                "terrarium:\n  name: crew\n  creatures:\n"
                f"    - {{name: probe, base_config: '{closed.as_posix()}/base'}}\n",
                "utf-8",
            )
        said = ""
        with _files_opened_in(closed) as opened:
            for url in (
                "/api/studio/creatures/probe",
                "/api/studio/workspace",
                "/api/configs/creatures",
                "/api/configs/terrariums",
            ):
                looked = client.get(url)
                assert looked.is_success, looked.text
                said += looked.text
            started = client.post(
                f"/api/sessions/active/{kind}", json={"config_path": str(folder)}
            )
            said += started.text
            assert "probe" in said
            if started.is_success:
                sid = started.json()["session_id"]
                prompt = client.get(
                    f"/api/sessions/{sid}/creatures/probe/system-prompt"
                )
                assert prompt.is_success, prompt.text
                said += prompt.text
        return opened, said

    opened, said = opened_and_started(ANN)
    assert not opened and SECRET not in said
    opened, _said = opened_and_started(TESS)
    assert opened
