"""``kt login codex``: what a person in a terminal is told to sign in, and how it ended."""

import pytest

from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.studio.identity.codex import oauth
from tests.helpers.logins.fake_codex_issuer import fake_codex_issuer

# The original: every test gets one that refuses in its place.
oauth_login = oauth.oauth_login


def test_a_code_is_shown_with_its_page_and_a_warning(monkeypatch, capsys):
    monkeypatch.setattr(oauth, "oauth_login", oauth_login)
    with fake_codex_issuer(monkeypatch) as issuer:
        assert oauth.run_login_blocking("code") == 0
    out = capsys.readouterr().out
    assert issuer.url in out and "ABCD-1234" in out
    assert "another person gave you this code, cancel" in out
    assert oauth.get_status() == {"authenticated": True, "expired": False}


@pytest.mark.parametrize("allowed", [True, False])
def test_the_page_can_be_copied_and_a_refusal_is_no_success(
    monkeypatch, capsys, allowed
):
    async def login(*, way, on_browser_url, on_device_code):
        on_browser_url("https://auth.example/authorize?x=1")
        if not allowed:
            raise SignInFailed("denied", service="ChatGPT")

    monkeypatch.setattr(oauth, "oauth_login", login)
    assert oauth.run_login_blocking() == (0 if allowed else 1)
    lines = capsys.readouterr().out.splitlines()
    assert "https://auth.example/authorize?x=1" in lines
    assert ("Not signed in: ChatGPT did not allow it." in lines) is not allowed
