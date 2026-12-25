"""What took the place of modules and functions of an older KohakuTerrarium."""

# A former module -> the one of today, which may take other arguments.
_NOW = {
    "kohakuterrarium.builtins.plugins.goal": "kohakuterrarium.terrarium.drive.goal_plugin",
    "kohakuterrarium.core.agent.history.message_history": (
        "kohakuterrarium.session.conversation.message_history"
    ),
    "kohakuterrarium.core.conversation.continuation": (
        "kohakuterrarium.session.conversation.continuation"
    ),
    "kohakuterrarium.core.mcp_registry": "kohakuterrarium.core.config.mcp_servers",
    "kohakuterrarium.laboratory.adapters": "kohakuterrarium.machines.answers",
    "kohakuterrarium.llm.tools.build": "kohakuterrarium.core.tools.schemas",
    "kohakuterrarium.builtins.tools.ask_user": "kohakuterrarium.builtins.tools.ask",
    "kohakuterrarium.builtins.tools.app": "kohakuterrarium.builtins.tools.canvas",
    "kohakuterrarium.builtins.tools.app.show": "kohakuterrarium.builtins.tools.canvas",
    "kohakuterrarium.builtins.tools.media.canvas_image": (
        "kohakuterrarium.builtins.tools.canvas"
    ),
    "kohakuterrarium.builtins.tools.search_memory": (
        "kohakuterrarium.builtins.tools.search_history"
    ),
    "kohakuterrarium.builtins.user_commands.scratchpad": (
        "kohakuterrarium.builtins.user_commands.memory"
    ),
    "kohakuterrarium.modules.sandbox.host_api": "kohakuterrarium.utils.network.host_api",
    "kohakuterrarium.studio.attach.pty": "kohakuterrarium.studio.node.attach.pty",
    "kohakuterrarium.studio.attach.widget_frames": (
        "kohakuterrarium.studio.node.attach.widget_frames"
    ),
    "kohakuterrarium.studio.sessions.memory": "kohakuterrarium.studio.sessions.search",
    "kohakuterrarium.studio.sessions.wiring": (
        "kohakuterrarium.studio.node.sessions.changing.wiring"
    ),
    **{
        f"kohakuterrarium.studio.sessions.creature.{name}": (
            f"kohakuterrarium.studio.node.creature.{name}"
        )
        for name in ("command", "model", "modules", "plugins", "state")
    },
    **{
        f"kohakuterrarium.session.memory.{name}": f"kohakuterrarium.session.search.{name}"
        for name in (
            "async_search",
            "blocks",
            "legacy",
            "navigation",
            "rebuild",
            "resources",
        )
    },
}

# A former function -> what does its work.
_INSTEAD = {
    "kohakuterrarium.utils.async_utils.run_with_timeout": "asyncio.wait_for",
    "kohakuterrarium.utils.async_utils.to_thread": "asyncio.to_thread",
}


def name_now(used: str) -> str:
    """What took the place of ``used``, or ``""`` when nothing is known of it."""
    return _NOW.get(used) or _INSTEAD.get(used, "")


def moved_modules() -> dict[str, str]:
    """Every former name with the one of today."""
    return dict(_NOW)


__all__ = ["moved_modules", "name_now"]
