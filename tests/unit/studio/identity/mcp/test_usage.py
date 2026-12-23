"""Where the search for creatures using an MCP server looks."""

from pathlib import Path

from kohakuterrarium.studio.identity.mcp.usage import find_creatures_using_server
from kohakuterrarium.utils.config_dir import config_dir


def test_only_the_packages_of_the_active_config_folder_are_searched():
    own = config_dir() / "packages"
    for root in (Path.home() / ".kohakuterrarium" / "packages", own):
        folder = root / "kit" / "creatures" / "helper"
        folder.mkdir(parents=True)
        (folder / "config.yaml").write_text("mcp_servers: [files]\n", encoding="utf-8")
    [found] = find_creatures_using_server("files")
    assert Path(found["path"]).is_relative_to(own)
