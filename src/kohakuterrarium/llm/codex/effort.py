"""Reasoning efforts the Codex backend takes, apart from the modes its client adds."""

# Catalog levels the Codex client turns into another effort plus instructions.
CODEX_CLIENT_MODES = frozenset({"ultra", "persistent"})

_REPLACEMENTS = {"ultra": "max", "persistent": ""}


def wire_effort(effort: str) -> str:
    """The effort to send for a configured one; empty leaves it to the model."""
    return _REPLACEMENTS.get(effort, effort)
