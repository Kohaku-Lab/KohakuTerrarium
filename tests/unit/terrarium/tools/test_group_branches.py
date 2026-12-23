"""Branch-coverage tests for the ``group_*`` tool surface.

Covers the error-handling arms and metadata accessors the
engine-driven happy-path tests in ``test_group_tools_engine`` don't
reach: resolution-error propagation, exception handling around engine
calls, and the tool-schema property bodies.
"""

from pathlib import Path

from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.tools import group as tg
from kohakuterrarium.terrarium.tools import channel as channel_mod
from kohakuterrarium.terrarium.tools import lifecycle as lifecycle_mod
from kohakuterrarium.terrarium.tools import wire as wire_mod

# ---------------------------------------------------------------------------
# tools_group._register_named — exception + executor branches
# ---------------------------------------------------------------------------


class TestRegisterNamedBranches:
    def test_register_exception_is_swallowed(self):
        """A registry whose ``register_tool`` raises does not abort the
        whole registration pass — the loop continues."""

        class _Reg:
            def __init__(self):
                self.attempts = 0

            def register_tool(self, tool):
                self.attempts += 1
                raise RuntimeError("registry full")

            def get_tool(self, name):
                return None

        class _Agent:
            registry = _Reg()
            executor = None

        agent = _Agent()
        # Must not raise; every group tool attempted.
        tg._register_named(agent, tg.GROUP_TOOL_NAMES)
        assert agent.registry.attempts == len(tg.GROUP_TOOL_NAMES)

    def test_executor_also_receives_registered_tool(self):
        """When the agent carries an executor, the tool is mirrored
        into it too."""
        registered = []

        class _Reg:
            def register_tool(self, tool):
                pass

            def get_tool(self, name):
                return None

        class _Exec:
            def register_tool(self, tool):
                registered.append(tool.tool_name)

        class _Agent:
            registry = _Reg()
            executor = _Exec()

        tg._register_named(_Agent(), ("send_channel",))
        assert registered == ["send_channel"]

    def test_unknown_tool_name_skipped(self):
        """A name absent from the builtin catalog is silently skipped —
        the registry never sees a ``None`` tool."""

        class _Reg:
            def __init__(self):
                self.registered = []

            def register_tool(self, tool):
                self.registered.append(tool)

            def get_tool(self, name):
                return None

        class _Agent:
            registry = _Reg()
            executor = None

        agent = _Agent()
        tg._register_named(agent, ("definitely_not_a_real_tool_xyz",))
        assert agent.registry.registered == []

    def test_executor_register_failure_swallowed(self):
        """An executor that rejects the tool doesn't break registration."""

        class _Reg:
            def register_tool(self, tool):
                pass

            def get_tool(self, name):
                return None

        class _Exec:
            def register_tool(self, tool):
                raise RuntimeError("executor closed")

        class _Agent:
            registry = _Reg()
            executor = _Exec()

        # Must not raise.
        tg._register_named(_Agent(), ("send_channel",))


# ---------------------------------------------------------------------------
# group_channel — error arms
# ---------------------------------------------------------------------------


class TestGroupChannelErrorArms:
    def test_metadata(self):
        tool = channel_mod.GroupChannelTool()
        assert tool.tool_name == "group_channel"
        assert tool.description
        assert tool.execution_mode.name == "DIRECT"
        schema = tool.get_parameters_schema()
        assert "action" in schema["properties"]

    async def test_resolution_error_propagates(self):
        """No environment on the context → clean error, not a crash."""
        tool = channel_mod.GroupChannelTool()
        result = await tool._execute(
            {"action": "create", "channel": "x"},
            context=ToolContext(
                agent_name="x", session=None, working_dir=Path("."), environment=None
            ),
        )
        assert result.error
        assert "environment" in result.error


# ---------------------------------------------------------------------------
# group_wire — metadata + error arms
# ---------------------------------------------------------------------------


class TestGroupWireBranches:
    def test_metadata(self):
        tool = wire_mod.GroupWireTool()
        assert tool.tool_name == "group_wire"
        assert tool.description
        assert tool.execution_mode.name == "DIRECT"
        assert "action" in tool.get_parameters_schema()["properties"]

    async def test_resolution_error_propagates(self):
        tool = wire_mod.GroupWireTool()
        result = await tool._execute(
            {"action": "add"},
            context=ToolContext(
                agent_name="x", session=None, working_dir=Path("."), environment=None
            ),
        )
        assert result.error
        assert "environment" in result.error

    async def test_remove_node_resolution_error(self):
        tool = lifecycle_mod.GroupRemoveNodeTool()
        result = await tool._execute(
            {"creature_id": "x"},
            context=ToolContext(
                agent_name="x", session=None, working_dir=Path("."), environment=None
            ),
        )
        assert result.error
        assert "environment" in result.error

    async def test_start_node_resolution_error(self):
        tool = lifecycle_mod.GroupStartNodeTool()
        result = await tool._execute(
            {"creature_id": "x"},
            context=ToolContext(
                agent_name="x", session=None, working_dir=Path("."), environment=None
            ),
        )
        assert result.error

    async def test_stop_node_resolution_error(self):
        tool = lifecycle_mod.GroupStopNodeTool()
        result = await tool._execute(
            {"creature_id": "x"},
            context=ToolContext(
                agent_name="x", session=None, working_dir=Path("."), environment=None
            ),
        )
        assert result.error
