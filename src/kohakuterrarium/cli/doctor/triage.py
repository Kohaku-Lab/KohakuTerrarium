"""``kt triage``: hand a problem with KT to a coding agent of the user."""

from kohakuterrarium.hosting.triage.triage import triage


def triage_cli(agent: str | None, model: str | None) -> int:
    """Run ``kt triage``; returns the exit code."""
    return triage(agent, model)


__all__ = ["triage_cli"]
