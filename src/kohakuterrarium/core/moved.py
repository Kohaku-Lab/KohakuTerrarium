"""What took the place of modules and functions of an older KohakuTerrarium."""

# A former module -> the one of today, which may take other arguments.
_NOW = {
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
