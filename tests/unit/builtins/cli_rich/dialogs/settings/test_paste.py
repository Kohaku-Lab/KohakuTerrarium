"""What a readme says about a server is pasted into the settings of the terminal."""

from kohakuterrarium.builtins.cli_rich.dialogs.settings.settings import SettingsOverlay


def test_what_a_readme_gives_fills_the_form():
    overlay = SettingsOverlay()
    overlay.open()
    overlay.tab = "MCP"
    pasted = '{"mcpServers": {"gh": {"command": "gh-mcp", "env": {"T": "<t>"}}}}'
    overlay.handle_text(pasted)
    form = overlay._form
    shown = {field.key: field.value for field in form.fields}
    assert (shown["name"], shown["command"], shown["env"]) == (
        "gh",
        "gh-mcp",
        "T=<t>",
    )
    assert "<t>" in form.message
