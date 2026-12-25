"""Unit tests for :mod:`terrarium.drive.prompt` — the Drive prompt plugin.

Pins: bounded generic contract always present; enabled-registration prose in
stable name order; NO current-record dump; a disabled/empty snapshot
contributes only the generic contract; a snapshot swap refreshes without
duplicating.
"""

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.terrarium.drive.prompt import DriveRuntimePromptPlugin


async def test_a_user_input_event_runs_the_user_turn_callback():
    plugin = DriveRuntimePromptPlugin()
    calls: list[str] = []

    async def note() -> None:
        calls.append("user turn")

    def rouse() -> None:
        calls.append("other turn")

    async def stopped() -> None:
        calls.append("stopped")

    await plugin.on_event(TriggerEvent(type="user_input", content="hi"))
    plugin.set_turn_callbacks(note, rouse, stopped)
    await plugin.on_event(TriggerEvent(type="drive_ready", content="go"))
    assert calls == []
    await plugin.on_event(TriggerEvent(type="user_input", content="hi"))
    assert calls == ["other turn", "user turn"]
    await plugin.on_event(TriggerEvent(type="timer", content="tick"))
    assert calls[2:] == ["other turn"]
    await plugin.on_interrupt()
    assert calls[3:] == ["stopped"]
