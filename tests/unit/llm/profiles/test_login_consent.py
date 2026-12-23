"""Consent to read the login files of other applications."""

import json
import time

import pytest

from kohakuterrarium.bootstrap.llm import coerce_llm_provider
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.codex.auth import (
    CodexTokens,
    valid_subscription_tokens,
)
from kohakuterrarium.llm.grok.auth import GrokTokens
from kohakuterrarium.llm.profiles import login_consent as consent
from kohakuterrarium.llm.profiles.types import LLMProfile
from kohakuterrarium.utils.config_dir import config_dir

pytestmark = pytest.mark.real_llm_provider


@pytest.fixture
def logins(tmp_path, monkeypatch):
    """A Codex CLI, a Grok CLI and an OpenCode login on a computer new to KT."""
    monkeypatch.setattr(consent, "_model_choice_counts", True)
    codex = consent.login_path(consent.CODEX_CLI)
    codex.parent.mkdir(parents=True, exist_ok=True)
    codex.write_text(
        json.dumps({"tokens": {"access_token": "codex-cli", "refresh_token": "r"}})
    )
    grok = tmp_path / "grok"
    grok.mkdir()
    (grok / "auth.json").write_text(
        json.dumps({"access_token": "grok-cli", "expires_at": time.time() + 86400})
    )
    opencode = tmp_path / "opencode.json"
    opencode.write_text(json.dumps({"xai": {"access": "opencode"}}))
    monkeypatch.setenv("GROK_HOME", str(grok))
    monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))
    monkeypatch.setenv("PATH", "")


def _session(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "old.kohakutr").write_bytes(b"")


def test_a_new_install_finds_the_logins_and_reads_none(logins):
    assert [consent.found(source) for source in consent.SOURCES] == [True] * 3
    assert [consent.allowed(source) for source in consent.SOURCES] == [False] * 3
    assert CodexTokens.load() is None
    assert GrokTokens.load_bootstrap_candidates() == []


async def test_the_error_names_the_login_that_waits(logins):
    with pytest.raises(LLMNotConfiguredError, match="kt setup"):
        await valid_subscription_tokens()
    consent.login_path(consent.CODEX_CLI).unlink()
    with pytest.raises(LLMNotConfiguredError) as error:
        await valid_subscription_tokens()
    assert "kt setup" not in str(error.value)


def test_each_source_is_agreed_to_and_withdrawn_on_its_own(logins):
    consent.allow(consent.GROK_CLI)
    assert [t.source for t in GrokTokens.load_bootstrap_candidates()] == ["grok-cli"]
    assert CodexTokens.load() is None
    consent.allow(consent.CODEX_CLI)
    assert CodexTokens.load().access_token == "codex-cli"
    consent.withdraw(consent.GROK_CLI)
    assert GrokTokens.load_bootstrap_candidates() == []
    assert CodexTokens.load().access_token == "codex-cli"


def test_choosing_a_model_chooses_its_logins_until_they_are_withdrawn(logins):
    profile = LLMProfile(
        name="p", model="gpt-5.6", provider="codex", backend_type="codex"
    )
    config = AgentConfig(name="a")
    coerce_llm_provider(profile, config)
    assert CodexTokens.load().access_token == "codex-cli"
    assert not consent.allowed(consent.GROK_CLI)
    consent.withdraw(consent.CODEX_CLI)
    coerce_llm_provider(profile, config)
    assert CodexTokens.load() is None
    consent.model_chosen("grok-subscription")
    assert consent.allowed(consent.GROK_CLI) and consent.allowed(consent.OPENCODE)
    coerce_llm_provider(profile, config)
    assert CodexTokens.load() is None, "another choice keeps the withdrawal"
    consent.allow(consent.CODEX_CLI)
    assert CodexTokens.load().access_token == "codex-cli"


def test_with_user_accounts_a_model_choice_reads_nothing(logins):
    consent.count_model_choices(False)
    consent.model_chosen("codex")
    assert not consent.allowed(consent.CODEX_CLI)


def test_a_model_choice_leaves_a_damaged_file_alone(logins):
    path = config_dir() / "login_consents.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{broken")
    consent.model_chosen("codex")
    assert path.read_text() == "{broken"


def test_a_trial_ends_with_its_block(logins):
    with consent.trial(consent.CODEX_CLI):
        assert CodexTokens.load().access_token == "codex-cli"
    assert CodexTokens.load() is None
    with pytest.raises(ValueError):
        consent.allow("somebody-else")


def test_kt_reads_its_own_login_without_asking(logins):
    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / "codex-auth.json").write_text(json.dumps({"access_token": "own"}))
    assert CodexTokens.load().access_token == "own"


@pytest.mark.parametrize("place", ["sessions", "users/ann/sessions", "elsewhere"])
def test_an_install_with_sessions_keeps_every_login(
    logins, tmp_path, monkeypatch, place
):
    folder = config_dir() / place
    if place == "elsewhere":
        folder = tmp_path / "elsewhere"
        monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    _session(folder)
    assert all(consent.allowed(source) for source in consent.SOURCES)


def test_an_install_with_only_a_default_keeps_that_provider(logins):
    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / "llm_profiles.yaml").write_text("default_model: codex/gpt-5.5\n")
    assert consent.allowed(consent.CODEX_CLI)
    assert not consent.allowed(consent.GROK_CLI)


def test_a_first_session_does_not_count_as_an_older_install(logins):
    consent.ensure_recorded()
    _session(config_dir() / "sessions")
    assert not consent.allowed(consent.CODEX_CLI)


def test_a_damaged_file_reads_nothing_and_stays(logins):
    _session(config_dir() / "sessions")
    path = config_dir() / "login_consents.json"
    path.write_text("{broken")
    assert not consent.allowed(consent.CODEX_CLI)
    assert path.read_text() == "{broken"
