"""KT and the Codex CLI share one login, whose refresh tokens work once each."""

import asyncio
import base64
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs

import httpx
import pytest

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.auth import CodexTokens, refresh_tokens
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.utils.file import atomic
from kohakuterrarium.utils.file.lock import FileLock
from tests.helpers.network.local_http import LocalHTTPServer

HOUR = 3600
ACCOUNT = "acct-1"


def _jwt(**claims) -> str:
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=")
    return f"h.{body.decode()}.s"


class TokenServer:
    """Renews a login once per refresh token and refuses a spent one."""

    def __init__(self):
        self.valid = {"r-start"}
        self.renewed, self.refused, self.clients = [], [], []
        self.delay = 0.0
        self.on_refusal = lambda: None
        self._lock = threading.Lock()
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers["Content-Length"])
                form = parse_qs(self.rfile.read(size).decode())
                server.clients.append((self.path, form["client_id"][0]))
                status, answer = server.answer(form["refresh_token"][0])
                body = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.http = LocalHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.http.server_port}"
        self.url = f"{self.address}/oauth/token"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def issue(self) -> dict:
        number = len(self.renewed) + 1
        self.valid.add(f"r-{number}")
        self.renewed.append(number)
        return {
            "access_token": _jwt(exp=time.time() + HOUR, number=number),
            "refresh_token": f"r-{number}",
            "id_token": f"id-{number}",
            "expires_in": HOUR,
        }

    def answer(self, token: str) -> tuple[int, dict]:
        time.sleep(self.delay)
        with self._lock:
            if token in self.valid:
                self.valid.discard(token)
                return 200, self.issue()
            self.refused.append(token)
        self.on_refusal()
        return 401, {"error": {"code": "refresh_token_reused"}}


class Cli:
    """What the Codex CLI does with its login file."""

    def __init__(self, server):
        self.server = server
        self.path = login_consent.login_path(login_consent.CODEX_CLI)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def sign_in(self, refresh="r-start", ends_in=-HOUR, **fields):
        refreshed = datetime.now(timezone.utc) - timedelta(days=5)
        self.save(
            {
                "auth_mode": "chatgpt",
                "OPENAI_API_KEY": None,
                "tokens": {
                    "id_token": "id-start",
                    "access_token": _jwt(exp=time.time() + ends_in, number=refresh),
                    "refresh_token": refresh,
                    "account_id": ACCOUNT,
                    "login_owner_id": "owner",
                },
                "last_refresh": refreshed.isoformat().replace("+00:00", "Z"),
                "a_later_field": {"kept": [1, 2.5, "é"]},
                **fields,
            }
        )

    def read(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, document: dict) -> None:
        self.path.write_text(json.dumps(document, indent=2), encoding="utf-8")

    def refresh(self) -> str:
        """Renew from what the file says; raises when the server refuses."""
        document = self.read()
        response = httpx.post(
            self.server.url,
            data={
                "client_id": "cli",
                "refresh_token": document["tokens"]["refresh_token"],
            },
        )
        response.raise_for_status()
        renewed = response.json()
        renewed.pop("expires_in")
        document["tokens"].update(renewed)
        self.save(document)
        return renewed["access_token"]


@pytest.fixture
def server(monkeypatch):
    server = TokenServer()
    monkeypatch.setattr(auth, "TOKEN_URL", server.url)
    monkeypatch.setattr(auth, "NEWER_LOGIN_SECONDS", 1.0, raising=False)
    yield server
    server.http.shutdown()
    server.http.server_close()


@pytest.fixture
def cli(server):
    cli = Cli(server)
    cli.sign_in()
    login_consent.allow(login_consent.CODEX_CLI)
    return cli


def _own_file():
    return auth._default_token_path()


def _other_fields(document: dict) -> dict:
    renewed = ("access_token", "refresh_token", "id_token")
    tokens = {k: v for k, v in document["tokens"].items() if k not in renewed}
    return {**document, "tokens": tokens, "last_refresh": None}


async def test_kt_and_the_cli_take_turns_with_one_login(server, cli):
    before = cli.read()
    for _ in range(4):
        renewed = await refresh_tokens(CodexTokens.load())
        document = cli.read()
        assert document["tokens"]["access_token"] == renewed.access_token
        assert document["tokens"]["refresh_token"] == renewed.refresh_token
        saved = datetime.fromisoformat(document["last_refresh"].replace("Z", "+00:00"))
        assert abs(saved.timestamp() - time.time()) < 60
        assert _other_fields(document) == _other_fields(before)

        await asyncio.to_thread(cli.refresh)

    assert len(server.renewed) == 8 and server.refused == []
    assert not _own_file().exists()
    assert not [p for p in cli.path.parent.iterdir() if "tmp" in p.name]


async def test_the_end_of_a_token_is_the_one_it_states(server, cli):
    cli.sign_in(ends_in=5 * HOUR)
    tokens = CodexTokens.load()
    assert tokens.is_expired() is False
    assert tokens.expires_at == pytest.approx(time.time() + 5 * HOUR, abs=60)

    document = cli.read()
    document["tokens"]["access_token"] = "opaque"
    cli.save(document)
    assert CodexTokens.load().is_expired() is True


async def test_what_the_cli_renewed_is_taken_without_asking_the_server(server, cli):
    held = CodexTokens.load()
    newer = await asyncio.to_thread(cli.refresh)
    assert (await refresh_tokens(held)).access_token == newer
    assert len(server.renewed) == 1 and server.refused == []


async def test_a_lost_race_ends_with_the_login_the_cli_got(server, cli):
    held = CodexTokens.load()
    won = server.issue()
    server.valid.discard("r-start")

    def save_soon():
        document = cli.read()
        document["tokens"].update(
            {k: v for k, v in won.items() if k in document["tokens"]}
        )
        threading.Timer(0.3, cli.save, [document]).start()

    server.on_refusal = save_soon
    assert (await refresh_tokens(held)).access_token == won["access_token"]


async def test_a_login_that_is_over_says_so_and_the_file_stays(server, cli):
    server.valid.clear()
    before = cli.path.read_bytes()
    with pytest.raises(LLMNotConfiguredError, match="no longer accepts.*codex login"):
        await auth.valid_subscription_tokens()
    assert cli.path.read_bytes() == before
    assert not _own_file().exists()


_PROCESS = """\
import asyncio, sys, time
from kohakuterrarium.llm.codex import auth
auth.TOKEN_URL = sys.argv[1]
tokens = auth.CodexTokens.load()
print("ready", flush=True)
sys.stdin.readline()
print(asyncio.run(auth.refresh_tokens(tokens)).access_token, flush=True)
"""


def _process(code, *args):
    return subprocess.Popen(
        [sys.executable, "-W", "ignore", "-c", code, *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )


@pytest.mark.timeout(120)
def test_two_kt_processes_at_once_renew_once(server, cli):
    server.delay = 0.5
    processes = [_process(_PROCESS, server.url) for _ in range(2)]
    try:
        for process in processes:
            assert process.stdout.readline() == "ready\n"
        for process in processes:
            process.stdin.write("\n")
            process.stdin.flush()
        answers = {process.communicate(timeout=60)[0].strip() for process in processes}
    finally:
        for process in processes:
            process.kill()
    assert answers == {cli.read()["tokens"]["access_token"]}
    assert len(server.renewed) == 1 and server.refused == []


@pytest.mark.timeout(60)
def test_a_process_killed_while_writing_leaves_the_old_file(server, cli):
    before = cli.path.read_bytes()
    code = _PROCESS.replace(
        "tokens =", "import os; os.fsync = lambda fd: os._exit(9)\ntokens =", 1
    )
    process = _process(code, server.url)
    process.communicate("\n", timeout=50)
    assert process.returncode == 9
    assert len(server.renewed) == 1
    assert cli.path.read_bytes() == before


async def test_a_write_that_fails_is_an_error_and_no_copy_is_kept(
    server, cli, monkeypatch
):
    before = cli.path.read_bytes()

    def refuse(*_):
        raise PermissionError("in use")

    monkeypatch.setattr(auth.cli_login, "WRITE_SECONDS", 0.1)
    monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(LLMNotConfiguredError, match="could not be saved there: in use"):
        await refresh_tokens(CodexTokens.load())
    assert cli.path.read_bytes() == before
    assert not _own_file().exists()
    assert not [p for p in cli.path.parent.iterdir() if "tmp" in p.name]


async def test_a_file_that_cannot_be_written_costs_no_refresh_token(server, cli):
    cli.path.chmod(0o400)
    try:
        if os.access(cli.path, os.W_OK):
            pytest.skip("this user may write read-only files")
        with pytest.raises(LLMNotConfiguredError, match="did not renew.*read-only"):
            await refresh_tokens(CodexTokens.load())
    finally:
        cli.path.chmod(0o600)
    assert server.renewed == server.refused == []


async def test_the_lock_of_the_cli_is_waited_for(server, cli):
    lock = FileLock(cli.path.parent / "auth.lock", note_holder=False)
    lock.acquire()
    renewing = asyncio.create_task(refresh_tokens(CodexTokens.load()))
    while not server.renewed:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)
    assert cli.read()["tokens"]["refresh_token"] == "r-start"
    lock.release()
    renewed = await renewing
    assert cli.read()["tokens"]["refresh_token"] == renewed.refresh_token == "r-1"
    assert (cli.path.parent / "auth.lock").read_bytes() == b""


async def test_an_account_the_cli_switched_to_meanwhile_is_used(server, cli):
    first = cli.read()
    held = CodexTokens.load()
    server.delay = 0.4
    renewing = asyncio.create_task(refresh_tokens(held))
    await asyncio.sleep(0.2)
    cli.sign_in("r-second", ends_in=HOUR, other_sessions=[first])

    assert (await renewing).refresh_token == "r-second"
    document = cli.read()
    assert document["tokens"]["refresh_token"] == "r-second"
    assert document["other_sessions"][0]["tokens"]["refresh_token"] == "r-1"


async def test_a_login_of_another_issuer_is_renewed_there(server, cli, monkeypatch):
    monkeypatch.setattr(auth, "TOKEN_URL", "http://127.0.0.1:9/never")
    document = cli.read()
    issued = {"issuer": f"{server.address}/own/", "client_id": "app_own"}
    document["tokens"]["oauth_provenance"] = issued
    cli.save(document)
    await refresh_tokens(CodexTokens.load())
    assert server.clients == [("/own/oauth/token", "app_own")]
    assert cli.read()["tokens"]["oauth_provenance"] == issued


async def test_a_cancelled_turn_does_not_lose_the_renewed_login(server, cli):
    server.delay = 0.3
    turn = asyncio.create_task(refresh_tokens(CodexTokens.load()))
    await asyncio.sleep(0.1)
    turn.cancel()
    with pytest.raises(asyncio.CancelledError):
        await turn
    assert (await refresh_tokens(CodexTokens.load())).refresh_token == "r-1"
    assert server.refused == []


# ── KT's own file ───────────────────────────────────────────────


def _own(refresh, account=""):
    tokens = CodexTokens("own", refresh, time.time() - HOUR, "id", account)
    tokens.save()
    return CodexTokens.load()


async def test_the_own_login_of_kt_never_touches_the_file_of_the_cli(server, cli):
    before = cli.path.read_bytes()
    server.valid.add("r-own")
    renewed = await refresh_tokens(_own("r-own"))
    assert CodexTokens.load(_own_file()).refresh_token == renewed.refresh_token

    server.valid.clear()
    with pytest.raises(httpx.HTTPStatusError):
        await refresh_tokens(_own("r-own"))
    assert _own_file().exists()
    assert cli.path.read_bytes() == before


async def test_an_old_copy_gives_way_to_a_living_login_of_the_cli(server, cli):
    cli.sign_in(ends_in=HOUR)
    taken = await refresh_tokens(_own("r-copy", ACCOUNT))
    assert taken.refresh_token == "r-start"
    assert not _own_file().exists()
    assert server.renewed == server.refused == []
    assert CodexTokens.load().source == cli.path


async def test_an_old_copy_stays_in_use_until_the_server_refuses_it(server, cli):
    server.valid.add("r-copy")
    assert (await refresh_tokens(_own("r-copy", ACCOUNT))).refresh_token == "r-1"
    assert _own_file().exists()
    assert cli.read()["tokens"]["refresh_token"] == "r-start"

    renewed = await refresh_tokens(_own("r-copy", ACCOUNT))
    assert cli.read()["tokens"]["refresh_token"] == renewed.refresh_token == "r-2"
    assert not _own_file().exists()


@pytest.mark.parametrize("other", ["account", "consent"])
async def test_a_copy_does_not_reach_for_a_login_it_may_not_use(server, cli, other):
    cli.sign_in(ends_in=HOUR)
    if other == "consent":
        login_consent.withdraw(login_consent.CODEX_CLI)
    before = cli.path.read_bytes()
    copy = _own("r-copy", ACCOUNT if other == "consent" else "acct-2")
    with pytest.raises(httpx.HTTPStatusError):
        await refresh_tokens(copy)
    assert _own_file().exists()
    assert cli.path.read_bytes() == before
