"""Unit tests for ``kt triage`` playbook sync and interactive agent picker."""

import io
from pathlib import Path

import pytest

from kohakuterrarium.cli.triage.agents import (
    TRIAGE_AGENTS,
    match_agent_answer,
    pick_agent,
)
from kohakuterrarium.cli.triage.playbook import TRIAGE_PLAYBOOK

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_bundled_playbook_matches_canonical_github_playbook():
    """Bundled playbook stays byte-identical to .github/triage/PLAYBOOK.md."""
    canonical = (REPO_ROOT / ".github" / "triage" / "PLAYBOOK.md").read_text(
        encoding="utf-8"
    )
    assert TRIAGE_PLAYBOOK == canonical


@pytest.mark.parametrize(
    ("answer", "expected_id"),
    [
        ("1", "claude"),
        ("2", "codex"),
        ("CLAUDE", "claude"),
        ("  codex  ", "codex"),
        ("0", None),
        ("3", None),
        ("unknown", None),
        ("", None),
    ],
)
def test_match_agent_answer(answer: str, expected_id: str | None):
    pair = (TRIAGE_AGENTS[0], TRIAGE_AGENTS[1])
    picked = match_agent_answer(pair, answer)
    assert (picked.id if picked else None) == expected_id


def test_pick_agent_retries_invalid_and_handles_cancel():
    pair = (TRIAGE_AGENTS[0], TRIAGE_AGENTS[1])
    stdout = io.StringIO()
    picked = pick_agent(pair, stdin=io.StringIO("99\ncodex\n"), stdout=stdout)
    assert picked is not None and picked.id == "codex"
    assert "[1] Claude Code" in stdout.getvalue()
    assert "[2] Codex" in stdout.getvalue()
    assert pick_agent(pair, stdin=io.StringIO(""), stdout=io.StringIO()) is None
    assert pick_agent(pair, stdin=io.StringIO("\x03\n"), stdout=io.StringIO()) is None
