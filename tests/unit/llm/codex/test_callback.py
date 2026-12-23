"""Unit tests for :mod:`kohakuterrarium.llm.codex.callback`."""

import socket
import threading
import urllib.error
import urllib.request

import pytest

from kohakuterrarium.llm.codex.callback import CallbackServer


def _asked(server: CallbackServer, path: str) -> tuple[int, str]:
    """One request at the server: its status and page."""
    answers = threading.Thread(target=server.handle_request, daemon=True)
    answers.start()
    url = f"http://127.0.0.1:{server.server_address[1]}{path}"
    try:
        with urllib.request.urlopen(url, timeout=5) as page:
            return page.status, page.read().decode()
    except urllib.error.HTTPError as refused:
        with refused:
            return refused.code, ""
    finally:
        answers.join(5)


def test_only_the_redirect_counts_as_the_answer(capfd):
    with CallbackServer(0) as server:
        assert server.server_address[0] == "127.0.0.1"
        assert _asked(server, "/favicon.ico")[0] == 404
        assert (server.answered, server.auth_code) == (False, None)
        status, page = _asked(server, "/auth/callback?code=c-1&state=s-1")
        assert status == 200 and "Authentication successful" in page
        assert (server.auth_code, server.callback_state) == ("c-1", "s-1")
        assert server.answered
    assert "c-1" not in "".join(capfd.readouterr()), "the code is not logged"


def test_a_refused_sign_in_is_an_answer_without_a_code():
    with CallbackServer(0) as server:
        _asked(server, "/auth/callback?error=access_denied&state=s-1")
        assert server.answered and server.auth_code is None


def test_a_port_in_use_is_told_at_once():
    with socket.socket() as taken:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            taken.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        with pytest.raises(OSError):
            CallbackServer(taken.getsockname()[1])
