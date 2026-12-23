"""Where the search for creatures using an MCP server looks."""

from pathlib import Path

from kohakuterrarium.studio.identity.mcp import usage
from kohakuterrarium.utils.config_dir import config_dir


def test_only_the_packages_of_the_active_config_folder_are_searched():
    (Path.home() / ".kohakuterrarium" / "packages").mkdir(parents=True)
    assert usage._candidate_roots() == []
    own = config_dir() / "packages"
    own.mkdir(parents=True)
    assert usage._candidate_roots() == [own]
