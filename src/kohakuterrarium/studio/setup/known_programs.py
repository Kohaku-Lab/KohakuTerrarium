"""The programs whose login KT can use, and the package that runs each."""

from dataclasses import dataclass

from kohakuterrarium.launcher.versions import is_newer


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
    # The same as ``sign_in``, for a terminal that opens no browser: it prints the address.
    sign_in_without_browser: str = ""
    # A version, and the command that signs in to an older one.
    older_sign_in: tuple[str, str] = ("", "")

    def sign_in_here(self, version: str) -> str:
        """The command that signs in to the ``version`` which KT keeps on this phone."""
        since, command = self.older_sign_in
        if is_newer(since, version):
            return command
        return self.sign_in_without_browser or self.sign_in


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
    sign_in="agy login",
    update="agy update",
    page="https://antigravity.google/docs/getting-started/?tab=cli",
    creature="@kt-agy/creatures/agy",
    sign_in_without_browser="agy login --no-browser",
    older_sign_in=("1.5.28", "agy acp --login"),
)
PROGRAMS: dict[str, Program] = {p.provider: p for p in (CLAUDE_CODE, ANTIGRAVITY)}
