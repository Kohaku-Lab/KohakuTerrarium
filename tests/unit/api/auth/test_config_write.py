"""Writing the ``[auth]`` section leaves everything else in ``config.toml`` as it was."""

import pytest

from kohakuterrarium.api.auth.config_write import read_config_toml, write_auth_section


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "not" / "made"))
    return tmp_path / "not" / "made" / "config.toml"


def test_what_is_written_is_read_again_beside_what_was_there(config):
    first = {
        "admin_token": 'has"quote\\backslash',
        "loopback_bypass": False,
        "session_expire_hours": 24,
        "hosts": ["a", "b"],
    }
    write_auth_section(first)
    text = config.read_text(encoding="utf-8")
    config.write_text(text + '\n[ui]\ntheme = "dark"\n', encoding="utf-8")
    write_auth_section({"host_token": "old"})
    write_auth_section({"host_token": "new"})
    assert read_config_toml() == {
        "auth": first | {"host_token": "new"},
        "ui": {"theme": "dark"},
    }


@pytest.mark.parametrize(
    "text, refusal",
    [
        ('version = 7\n\n[auth]\nhost_token = "x"\n', "top-level scalars"),
        ('[auth]\nhost_token = "x"\n\n[other.deeper]\nkey = "v"\n', "nested tables"),
    ],
)
def test_a_file_it_could_not_write_again_is_left_alone(config, text, refusal):
    config.parent.mkdir(parents=True)
    config.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=refusal):
        write_auth_section({"admin_token": "y"})
    assert config.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("broken", [None, "text", "folder"])
def test_a_file_that_cannot_be_read_holds_nothing(config, broken):
    config.parent.mkdir(parents=True)
    if broken == "text":
        config.write_text("this is not = [ toml\nat all", encoding="utf-8")
    elif broken:
        config.mkdir()
    assert read_config_toml() == {}
