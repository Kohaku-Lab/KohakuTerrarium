"""Say in the chat that a call waits for the user."""

from kohakuterrarium.modules.tool.base import ToolContext


def tell_waiting(
    tool_name: str, context: ToolContext | None, about: str, window: str = ""
) -> None:
    """Show what the call waits for, on its card; an empty ``about`` says it goes on."""
    router = getattr(getattr(context, "agent", None), "output_router", None)
    if router is None:
        return
    router.notify_activity(
        "tool_waiting",
        f"[{tool_name}] {about or 'goes on'}",
        metadata={
            "job_id": context.job_id,
            "waiting_for": "user" if about else "",
            "waiting_for_tool": "you" if about else "",
            "waiting_for_about": about,
            "waiting_for_window": window,
        },
    )
