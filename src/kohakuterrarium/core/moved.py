"""Modules of an older KohakuTerrarium that have another name now."""

_NOW = {
    "kohakuterrarium.builtins.tools.ask_user": "kohakuterrarium.builtins.tools.ask",
    "kohakuterrarium.builtins.tools.media.canvas_image": (
        "kohakuterrarium.builtins.tools.canvas"
    ),
    "kohakuterrarium.builtins.tools.search_memory": (
        "kohakuterrarium.builtins.tools.search_history"
    ),
    "kohakuterrarium.builtins.tools.show_card": "kohakuterrarium.builtins.tools.ask",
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


def name_now(module: str) -> str:
    """What took the place of ``module``, or ``""`` when nothing is known of it."""
    return _NOW.get(module, "")


def moved_modules() -> dict[str, str]:
    """Every former name with the one of today."""
    return dict(_NOW)


__all__ = ["moved_modules", "name_now"]
