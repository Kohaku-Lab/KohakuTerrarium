"""``llm/grok/auth.py``: logins of other programs are read, and never renewed by KT."""

import asyncio
import json
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from kohakuterrarium.llm.grok import auth as grok_auth
from kohakuterrarium.llm.grok.auth import (
    GROK_CLI_BASE_URL,
    GROK_CLI_SOURCE,
    OPENCODE_SOURCE,
    GrokTokens,
)
from kohakuterrarium.llm.profiles import login_consent

NOW = 2_000_000_000.0
MINUTE, HOUR = 60, 3600


class Programs:
    """The files of the Grok CLI and of OpenCode, and the CLI when KT runs it."""

    def __init__(self, folder):
        self.home, self.opencode_file = folder / "grok", folder / "opencode.json"
        self.home.mkdir()
        self.program = self.home / "bin" / "grok.exe"
        self.version_answer = SimpleNamespace(returncode=1, stdout="", stderr="")
        self.version_asked = []
        self.renewals = 0

    def cli(self, access, seconds_left=HOUR, **more):
        ends = datetime.fromtimestamp(NOW + seconds_left, timezone.utc).isoformat()
        login = {"key": access, "expires_at": ends.replace("+00:00", "Z"), **more}
        text = json.dumps({"issuer/client": login})
        (self.home / "auth.json").write_text(text, encoding="utf-8")

    def opencode(self, access, seconds_left=HOUR, provider="xai"):
        ends = int((NOW + seconds_left) * 1000)
        login = {"type": "oauth", "access": access, "refresh": "r-canary"}
        text = json.dumps({provider: {**login, "expires": ends}})
        self.opencode_file.write_text(text, encoding="utf-8")

    def install(self, version="grok 1.2.3\n", returncode=0):
        self.program.parent.mkdir()
        self.program.write_bytes(b"placeholder")
        self.version_answer.returncode = returncode
        self.version_answer.stdout = version

    def run(self, *_args, **_options):
        self.version_asked.append(threading.get_ident())
        return self.version_answer


@pytest.fixture
def programs(tmp_path, monkeypatch):
    made = Programs(tmp_path)

    def executable():
        return str(made.program) if made.program.exists() else None

    login_consent.allow(login_consent.GROK_CLI)
    login_consent.allow(login_consent.OPENCODE)
    monkeypatch.setenv("GROK_HOME", str(made.home))
    monkeypatch.setenv("OPENCODE_AUTH_FILE", str(made.opencode_file))
    monkeypatch.setattr(grok_auth, "_grok_cli_executable", executable)
    monkeypatch.setattr(grok_auth.subprocess, "run", made.run)
    monkeypatch.setattr(grok_auth, "_grok_version_cache", {})
    monkeypatch.setattr(grok_auth.time, "time", lambda: NOW)
    return made


@pytest.fixture
def renews(programs, monkeypatch):
    """Say what the CLI does when KT asks it to renew its login."""

    def set_to(action):
        async def run():
            programs.renewals += 1
            await asyncio.sleep(0)
            action()
            return False  # Only the file counts, not what the program says.

        monkeypatch.setattr(grok_auth, "_run_grok_models", run)

    return set_to


@pytest.mark.parametrize(
    ("cli", "opencode", "sources"),
    [
        (("a",), ("b",), [GROK_CLI_SOURCE, OPENCODE_SOURCE]),
        (None, ("b",), [OPENCODE_SOURCE]),
        (("a", -MINUTE), ("b",), [OPENCODE_SOURCE]),
        (("a",), ("b", -MINUTE), [GROK_CLI_SOURCE]),
        (None, ("b", HOUR, "openai"), []),
        ('{"cursor::session":{"key":"cursor"}}', None, []),
        ('{"key":"cursor","oidc_issuer":"https://cursor.com/"}', None, []),
        ('{"login":{"key":"cursor","api_origin":"https://api2.cursor.sh"}}', None, []),
        ('{"cursor::session":{"key":"cursor"}}', ("b",), [OPENCODE_SOURCE]),
        ('{"access_token":"legacy"}', None, [GROK_CLI_SOURCE]),
        ("{bad", None, []),
        (None, None, []),
    ],
)
def test_the_cli_goes_first_and_ended_or_broken_logins_are_left_out(
    programs, cli, opencode, sources
):
    if isinstance(cli, str):
        (programs.home / "auth.json").write_text(cli, encoding="utf-8")
    elif cli:
        programs.cli(*cli, refresh_token="r-canary")
    if opencode:
        programs.opencode(*opencode)
    files = [path for path in programs.home.parent.rglob("*.json")]
    before = [path.read_bytes() for path in files]
    found = GrokTokens.load_candidates()
    assert [token.source for token in found] == sources
    assert GrokTokens.available() is bool(sources)
    assert [path.read_bytes() for path in files] == before
    assert "r-canary" not in str([vars(token) for token in found])


def test_the_cli_has_a_server_of_its_own_for_chats_and_names_itself(programs):
    programs.cli("access-canary")
    (programs.home / ".metadata_version").write_text("1.0.5\n", encoding="utf-8")
    [token] = GrokTokens.load_candidates()
    assert token.extra_headers == {
        "X-XAI-Token-Auth": "xai-grok-cli",
        "x-authenticateresponse": "authenticate-response",
        "x-grok-client-identifier": "grok-shell",
        "x-grok-client-mode": "interactive",
        "x-grok-client-version": "1.0.5",
    }
    assert token.base_url == GROK_CLI_BASE_URL
    assert token.media_base_url == "https://api.x.ai/v1"
    assert "access-canary" not in repr(token)


@pytest.mark.parametrize(
    ("file", "program", "sent"),
    [
        ("1.0.5\r\nx-injected: yes", None, None),
        (None, ("grok 1.0.13 (5e9a58528b76)\n", 0), "1.0.13"),
        ("1.0.5", ("grok 9.9.9\n", 1), "1.0.5"),
    ],
)
def test_the_version_in_the_header(programs, file, program, sent):
    programs.cli("usable")
    if file:
        (programs.home / ".metadata_version").write_text(file, encoding="utf-8")
    if program:
        programs.install(*program)
    for _ in range(2):
        [token] = GrokTokens.load_candidates()
        assert token.extra_headers.get("x-grok-client-version") == sent
    assert len(programs.version_asked) == (1 if program else 0)


def test_the_program_beside_the_login_is_found(tmp_path, monkeypatch):
    program = tmp_path / "bin" / "grok.exe"
    program.parent.mkdir()
    program.write_bytes(b"placeholder")
    monkeypatch.setenv("GROK_HOME", str(tmp_path))
    monkeypatch.setattr(grok_auth.shutil, "which", lambda name: None)
    monkeypatch.setattr(grok_auth.os, "access", lambda path, mode: True)
    assert grok_auth._grok_cli_executable() == str(program)


@pytest.mark.parametrize("opencode", [False, True])
def test_an_ended_login_of_the_cli_counts_while_the_cli_can_renew_it(
    programs, opencode
):
    programs.install()
    programs.cli("ended", -MINUTE)
    if opencode:
        programs.opencode("valid")
    start = GrokTokens.load_bootstrap_candidates()
    assert [t.source for t in start] == [
        OPENCODE_SOURCE if opencode else GROK_CLI_SOURCE
    ]
    assert GrokTokens.available() is True
    # What tells how much is used must see it also beside a valid OpenCode.
    assert GrokTokens.load_cli_candidate().expires_at == NOW - MINUTE


class TestRenewing:
    @pytest.mark.parametrize(
        ("minutes_left", "renewals", "used"), [(29, 1, "new"), (31, 0, "old")]
    )
    async def test_the_cli_is_asked_in_the_last_half_hour_and_once_for_all(
        self, programs, renews, minutes_left, renewals, used
    ):
        programs.cli("old", minutes_left * MINUTE)
        renews(lambda: programs.cli("new", 6 * HOUR))
        found = await asyncio.gather(*(GrokTokens.ensure_fresh_cli() for _ in range(2)))
        assert [token.access_token for token in found] == [used, used]
        assert programs.renewals == renewals

    async def test_who_read_the_old_login_late_does_not_ask_again(
        self, programs, renews, monkeypatch
    ):
        programs.cli("old", MINUTE)
        renewed, loads = threading.Event(), []
        real_load = grok_auth._load_grok_cli_token

        def second_read_is_late():
            token = real_load()
            loads.append(token.access_token)
            if len(loads) == 2 and loads[1] == "old":
                assert renewed.wait(30)
                deadline = time.monotonic() + 10
                while grok_auth._refresh_tasks and time.monotonic() < deadline:
                    time.sleep(0.01)
            return token

        def renew():
            programs.cli("new", 6 * HOUR)
            renewed.set()

        renews(renew)
        monkeypatch.setattr(grok_auth, "_load_grok_cli_token", second_read_is_late)
        try:
            both = asyncio.gather(*(GrokTokens.ensure_fresh_cli() for _ in range(2)))
            found = await asyncio.wait_for(both, 30)
        finally:
            renewed.set()
        assert [token.access_token for token in found] == ["new", "new"]
        assert programs.renewals == 1

    async def test_the_same_login_again_is_no_new_one(self, programs, renews):
        programs.cli("same", 6 * HOUR)
        renews(lambda: None)
        assert await GrokTokens.ensure_fresh_cli(force=True) is None

    async def test_a_program_that_does_not_start_leaves_the_login_as_it_is(
        self, programs
    ):
        programs.install()
        programs.cli("old", MINUTE)
        assert await GrokTokens.ensure_fresh_cli() is None

    async def test_a_failure_tells_nothing_of_the_login(self, programs, renews):
        programs.cli("access-canary", MINUTE)

        def fail():
            raise RuntimeError("access-canary leaked from cli")

        renews(fail)
        with pytest.raises(grok_auth.GrokAuthError) as caught:
            await GrokTokens.ensure_fresh_cli()
        assert caught.value.kind == "unavailable"
        assert "canary" not in str(caught.value) and "leaked" not in str(caught.value)

    @pytest.mark.parametrize(("minutes_left", "reads"), [(31, 1), (1, 2)])
    async def test_files_and_the_version_are_read_beside_the_event_loop(
        self, programs, renews, monkeypatch, minutes_left, reads
    ):
        programs.install()
        programs.cli("old", minutes_left * MINUTE)
        renews(lambda: programs.cli("new", 6 * HOUR))
        real_load, threads = grok_auth._load_grok_cli_token, []

        def load():
            threads.append(threading.get_ident())
            return real_load()

        monkeypatch.setattr(grok_auth, "_load_grok_cli_token", load)
        token = await GrokTokens.ensure_fresh_cli()
        assert token.extra_headers["x-grok-client-version"] == "1.2.3"
        assert len(threads) == reads and programs.version_asked
        assert threading.get_ident() not in threads + programs.version_asked
