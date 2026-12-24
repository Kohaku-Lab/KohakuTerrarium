"""The programs whose login KT can use, and the package that runs each."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Program:
    """A command line program with its own login, and the package that uses it."""

    provider: str
    name: str
    command: str
    package: str
    repo: str
    sign_in: str
    update: str
    page: str
    model: str = ""
    creature: str = ""
    status: tuple[str, ...] = ()


CLAUDE_CODE = Program(
    provider="claude-code",
    name="Claude Code",
    command="claude",
    package="kt-claude-code",
    repo="https://github.com/Kohaku-Lab/kt-claude-code",
    sign_in="claude auth login",
    update="claude update",
    page="https://code.claude.com/docs/en/setup",
    model="claude-code-sonnet",
    status=("auth", "status", "--json"),
)
ANTIGRAVITY = Program(
    provider="agy",
    name="Google Antigravity",
    command="agy",
    package="kt-agy",
    repo="https://github.com/Kohaku-Lab/kt-agy",
    sign_in="agy acp --login",
    update="agy update",
    page="https://antigravity.google/docs/getting-started/?tab=cli",
    creature="@kt-agy/creatures/agy",
)
PROGRAMS: dict[str, Program] = {p.provider: p for p in (CLAUDE_CODE, ANTIGRAVITY)}
