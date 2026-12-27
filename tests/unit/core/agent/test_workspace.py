"""Unit tests for :mod:`kohakuterrarium.core.agent.workspace`."""

import types

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent.workspace import WorkspaceController
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.testing.llm import ScriptedLLM


class TestSet:

    async def test_model_hears_of_the_new_folder_and_old_paths_stay(self, tmp_path):
        """Before its first message in the prompt, later beside its next message."""
        first, second, third = (tmp_path / name for name in "abc")
        for folder in (first, second, third):
            folder.mkdir()
        (first / "x.py").write_text("", encoding="utf-8")
        agent = await Agent.build(
            AgentConfig(
                name="alice", system_prompt="Hi.", tools=[ToolConfigItem(name="read")]
            ),
            llm=ScriptedLLM(["ok"]),
            pwd=str(first),
            io="headless",
        )
        assert f"Working folder: {first.as_posix()}." in agent.get_system_prompt()
        agent.workspace.set(second)
        assert f"Working folder: {second.as_posix()}." in agent.get_system_prompt()
        agent.workspace.set(first)
        prompt = agent.get_system_prompt()
        agent.controller.conversation.append("user", "see sub/../x.py")
        agent.workspace.set(third)
        assert agent.get_system_prompt() == prompt
        slip = agent.waiting_slip("workspace", "folder")
        assert f"Working folder: {third.as_posix()}." in slip.text
        assert agent.known_files.with_name("x.py") == [str(first / "x.py")]
        await agent.stop()

    @pytest.mark.parametrize(
        "path, says", [("", "required"), ("f.txt", "not a directory")]
    )
    def test_what_is_no_folder_is_refused(self, tmp_path, monkeypatch, path, says):
        (tmp_path / "f.txt").write_text("x")
        monkeypatch.chdir(tmp_path)
        ws = WorkspaceController(types.SimpleNamespace(running_turn=None))
        with pytest.raises(ValueError, match=says):
            ws.set(path)

    def test_mid_turn_rejected(self, tmp_path):
        ws = WorkspaceController(types.SimpleNamespace(running_turn=object()))
        with pytest.raises(RuntimeError, match="Interrupt"):
            ws.set(tmp_path)
