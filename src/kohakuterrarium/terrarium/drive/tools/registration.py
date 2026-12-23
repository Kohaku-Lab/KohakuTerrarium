"""Every Drive tool by name."""

from kohakuterrarium.terrarium.drive.tools.group import build_group_drive_tools
from kohakuterrarium.terrarium.drive.tools.self_service import (
    build_self_service_tools,
)

DRIVE_TOOLS = {
    tool.tool_name: tool
    for tool in (*build_self_service_tools(), *build_group_drive_tools())
}

__all__ = ["DRIVE_TOOLS"]
