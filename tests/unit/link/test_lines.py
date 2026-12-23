"""Unit tests for :mod:`kohakuterrarium.link.lines`."""

from kohakuterrarium.link.lines import invitation_text


def test_every_command_names_the_address_the_agent_reaches():
    lines = invitation_text("aa-bb", "http://box:9/").splitlines()
    assert "kt-link join aa-bb --at http://box:9" in lines
    assert lines[-1].startswith(
        "Whatever you do in KT, do it with plain kt-link commands"
    )
    [fetch] = [line for line in lines if line.startswith("python -c")]
    assert "'http://box:9/api/link/kt-link.py', 'kt-link.py'" in fetch
    # Without $, backticks or ! the line means the same in every shell.
    assert not set("$`!%") & set(fetch)
