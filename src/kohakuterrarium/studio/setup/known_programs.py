"""The programs whose login KT can use, and the package that runs each."""

from dataclasses import dataclass

from kohakuterrarium.launcher.versions import is_newer
from kohakuterrarium.utils.deferred import deferred

list_packages = deferred("kohakuterrarium.packages.walk:list_packages")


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
    # The versions of the program and of its package that know this sign-in, and the command
    # of those before.
    sign_in_since: tuple[str, str] = ("", "")
    older_sign_in: str = ""

    def sign_in_here(self, version: str = "") -> str:
        """The command that signs in, in a terminal that KT shows. ``version`` is that of
        the program which KT keeps on a phone."""
        here = (version, self._package_version() if version else "")
        if any(map(is_newer, self.sign_in_since, here)):
            return self.older_sign_in
        return self.sign_in_without_browser or self.sign_in

    def _package_version(self) -> str:
        """Empty when the package is not installed."""
        found = (one for one in list_packages() if one["name"] == self.package)
        return str(next(found, {}).get("version") or "")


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
    sign_in_since=("1.5.28", "0.1.9"),
    older_sign_in="agy acp --login",
)
PROGRAMS: dict[str, Program] = {p.provider: p for p in (CLAUDE_CODE, ANTIGRAVITY)}
