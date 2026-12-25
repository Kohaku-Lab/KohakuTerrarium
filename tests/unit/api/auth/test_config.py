"""Where a setting of ``api.auth.config`` is taken from, and which words it knows."""

import pytest

from kohakuterrarium.api.auth.config import (
    AuthConfig,
    load_auth_config,
    unread_settings,
)
from kohakuterrarium.utils.config_dir import config_dir


@pytest.fixture
def config():
    path = config_dir() / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def test_nothing_set_means_everything_is_off(config):
    """What guards KT without a word from its owner is written out here."""
    for text in (None, "[auth\nnot really toml"):
        if text:
            config.write_text(text, encoding="utf-8")
        found = load_auth_config()
        assert found == AuthConfig()
        assert not (found.host_token_enabled or found.admin_token_enabled)
        assert (found.multi_user_enabled, found.registration) == (False, "admin_only")
        assert (found.loopback_bypass, found.refuse_public_without_login) == (
            True,
            True,
        )
        assert found.bcrypt_rounds >= 12
        assert (found.session_expire_hours, found.session_idle_minutes) == (2160, 0)


@pytest.mark.parametrize(
    "env, file, toml, expected",
    [
        (None, None, "toml", "toml"),
        ("env", None, "toml", "env"),
        ("   env   ", None, None, "env"),
        # Set to nothing on purpose: the token is off, whatever the file says.
        ("", None, "toml", ""),
        (None, "\n\nfile\nsecond line\n", None, "file"),
        ("env", "file", None, "env"),
        (None, "missing", None, ""),
    ],
)
def test_the_order_of_the_places(
    monkeypatch, tmp_path, config, env, file, toml, expected
):
    secret = tmp_path / "host_token"
    if file and file != "missing":
        secret.write_text(file, encoding="utf-8")
    if file:
        monkeypatch.setenv("KT_AUTH_HOST_TOKEN_FILE", str(secret))
    if env is not None:
        monkeypatch.setenv("KT_AUTH_HOST_TOKEN", env)
    if toml:
        config.write_text(f'[auth]\nhost_token = "{toml}"\n', encoding="utf-8")
    found = load_auth_config()
    assert (found.host_token, found.host_token_enabled) == (expected, bool(expected))
    named = [one.setting.partition("=")[0] for one in unread_settings()]
    assert named == (["KT_AUTH_HOST_TOKEN_FILE"] if file == "missing" else [])


class TestWords:
    """What each setting understands, wherever it stands, and what is said of the rest."""

    @pytest.mark.parametrize(
        "field, raw, expected",
        [
            ("multi_user", "optional", "optional"),
            ("multi_user", " Required ", "required"),
            ("multi_user", "no", "off"),
            ("multi_user", True, "required"),
            ("multi_user", "1", "required"),
            ("multi_user", False, "off"),
            ("registration", "invite-only", "invite_only"),
            ("registration", "OPEN", "open"),
            ("loopback_bypass", "OFF", False),
            ("loopback_bypass", 0, False),
            ("refuse_public_without_login", "yes", True),
            ("refuse_public_without_login", "0", False),
            ("session_expire_hours", "24", 24),
            ("bcrypt_rounds", 10, 10),
        ],
    )
    def test_understood(self, monkeypatch, config, field, raw, expected):
        text = str(raw).lower() if isinstance(raw, (bool, int)) else f'"{raw}"'
        config.write_text(f"[auth]\n{field} = {text}\n", encoding="utf-8")
        assert getattr(load_auth_config(), field) == expected
        assert unread_settings() == []
        config.unlink()
        monkeypatch.setenv(f"KT_AUTH_{field.upper()}", str(raw))
        assert getattr(load_auth_config(), field) == expected
        assert unread_settings() == []

    @pytest.mark.parametrize(
        "field, raw, stored",
        [
            ("multi_user", "requierd", "required"),
            ("registration", "wide_open", "invite_only"),
            ("loopback_bypass", "maybe", False),
            ("session_idle_minutes", "30m", 45),
        ],
    )
    def test_not_understood_is_named_and_counts_as_not_set(
        self, monkeypatch, config, field, raw, stored
    ):
        monkeypatch.setenv(f"KT_AUTH_{field.upper()}", raw)
        [one] = unread_settings()
        assert one.setting == f"KT_AUTH_{field.upper()}={raw}"
        assert getattr(load_auth_config(), field) == getattr(AuthConfig(), field)
        text = str(stored).lower() if not isinstance(stored, str) else f'"{stored}"'
        config.write_text(f"[auth]\n{field} = {text}\n", encoding="utf-8")
        assert getattr(load_auth_config(), field) == stored
        monkeypatch.setenv(f"KT_AUTH_{field.upper()}", "")
        assert unread_settings() == []
        config.write_text(f'[auth]\n{field} = "{raw}"\n', encoding="utf-8")
        [one] = unread_settings()
        assert one.setting == f"config.toml: {field}={raw}"
