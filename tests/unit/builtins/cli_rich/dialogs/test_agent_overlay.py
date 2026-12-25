"""The list of creatures over the inline terminal: its order, filter and keys."""

import pytest
from rich.console import Console

from kohakuterrarium.builtins.cli_rich.creature_status import CreatureStatus
from kohakuterrarium.builtins.cli_rich.dialogs.agent_overlay import AgentOverlay


@pytest.fixture
def overlay():
    creatures = [
        ("alpha", "working", "running tests", "openai/gpt-5"),
        ("beta", "idle", "idle 2m", "anthropic/claude-fable-5"),
        ("gamma", "waiting", "needs: confirm", "x" * 90),
        ("delta", "stopped", "stopped", ""),
    ]
    statuses = [
        CreatureStatus(
            creature_id=name, name=name, state=state, activity=activity, model=model
        )
        for name, state, activity, model in creatures
    ]
    overlay = AgentOverlay(get_statuses=lambda: statuses)
    overlay.focused = []
    overlay.on_focus = overlay.focused.append
    overlay.open()
    return overlay


def _visible(overlay):
    return [status.name for status in overlay.state.visible()]


@pytest.mark.parametrize(
    "typed, found",
    [
        ("", ["gamma", "alpha", "beta", "delta"]),
        ("BETA", ["beta"]),
        ("confirm", ["gamma"]),
    ],
)
def test_who_waits_stands_first_and_typing_filters(overlay, typed, found):
    for letter in typed:
        overlay.handle_text(letter)
    assert _visible(overlay) == found
    assert overlay.state.selected_id == found[0]


def test_the_arrows_go_round_and_enter_shows_the_creature(overlay):
    gone_to = []
    for key in ("down", "down", "down", "down", "up"):
        overlay.handle_key(key)
        gone_to.append(overlay.state.selected_id)
    assert gone_to == ["alpha", "beta", "delta", "gamma", "delta"]
    overlay.handle_key("up")
    overlay.handle_key("enter")
    assert overlay.focused == ["beta"] and overlay.visible is False
    assert overlay.handle_key("down") is False


def test_each_row_names_its_model(overlay):
    console = Console(width=200, record=True, color_system=None)
    console.print(overlay.render())
    text = console.export_text()
    assert "openai/gpt-5" in text and "anthropic/claude-fable-5" in text
    assert "x" * 20 in text and "x" * 90 not in text
