"""``pwd_guard`` agent option: how paths outside the working directory are treated."""

import pytest

from kohakuterrarium import Agent
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.testing.llm import ScriptedLLM


def _write(tmp_path, extra=""):
    (tmp_path / "config.yaml").write_text(
        "name: guard\nsystem_prompt: offline\ninput: {type: none}\n"
        "output: {type: stdout}\n" + extra
    )
    return tmp_path


class TestPwdGuardConfig:
    @pytest.mark.parametrize(
        "written, mode",
        [
            ("", "warn"),
            ("pwd_guard: warn\n", "warn"),
            ("pwd_guard: block\n", "block"),
            # YAML reads this as False.
            ("pwd_guard: off\n", "off"),
            ("controller:\n  pwd_guard: block\n", "block"),
        ],
    )
    def test_the_written_value_is_read(self, tmp_path, written, mode):
        assert load_agent_config(_write(tmp_path, written)).pwd_guard == mode

    def test_unknown_value_is_a_config_error_naming_the_choices(self, tmp_path):
        with pytest.raises(ConfigError, match="pwd_guard.*warn.*block.*off"):
            load_agent_config(_write(tmp_path, "pwd_guard: strict\n"))


class TestPwdGuardOnARunningAgent:
    async def _agent(self, tmp_path, mode):
        cfg = _write(tmp_path, f"pwd_guard: {mode}\n")
        return await Agent.build(
            str(cfg), llm=ScriptedLLM(["ok"]), io="headless", pwd=tmp_path
        )

    async def test_warn_runs_the_call_and_says_so_once(self, tmp_path):
        work = tmp_path / "work"
        work.mkdir()
        agent = await self._agent(work, "warn")
        outside = tmp_path / "elsewhere.txt"

        async def run(name, **args):
            job = await agent.executor.submit(name, {"path": str(outside), **args})
            return await agent.executor.wait_for(job)

        for tool in (WriteTool(), ReadTool()):
            agent.executor.register_tool(tool)
        written = await run("write", content="hello")
        assert written.error is None and outside.read_text() == "hello"
        assert written.output.startswith("Note: ")
        assert "outside the working directory" in written.output
        read = await run("read")
        assert "hello" in read.output and "Note: " not in read.output

    async def test_block_goes_along_with_the_working_directory(self, tmp_path):
        """What the user attached can be read from every folder."""
        work, moved = tmp_path / "work", tmp_path / "moved"
        for folder in (work, moved):
            folder.mkdir()
            (folder / "here.txt").write_text(f"in {folder.name}", encoding="utf-8")
        attached = tmp_path / "attached.txt"
        attached.write_text("a list", encoding="utf-8")
        agent = await self._agent(work, "block")
        agent.executor.register_tool(ReadTool())
        agent.executor._path_guard.allow_session_path(attached)

        async def read(path):
            job = await agent.executor.submit("read", {"path": str(path)})
            return await agent.executor.wait_for(job)

        for now, other in ((work, moved), (moved, work)):
            agent.workspace.set(now)
            assert f"in {now.name}" in (await read(now / "here.txt")).output
            assert "Access denied" in (await read(other / "here.txt")).error
            assert "a list" in (await read(attached)).output
