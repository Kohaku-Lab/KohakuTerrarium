"""Where plugins keep files that outlive a session."""

import pytest

from kohakuterrarium.utils.plugin_data import plugin_data_dir


def test_accounts_and_plugins_have_folders_of_their_own(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))

    alone = plugin_data_dir(None, "journal")
    user = plugin_data_dir(tmp_path / "users" / "7", "journal")

    assert alone == tmp_path / "config" / "plugins" / "journal"
    assert user == tmp_path / "users" / "7" / "plugins" / "journal"
    assert alone.is_dir() and user.is_dir()
    assert plugin_data_dir(None, "other") != alone


@pytest.mark.parametrize("name", ["../../escape", "a/b", "C:\\x", "..hidden"])
def test_a_name_never_leaves_the_plugins_folder(tmp_path, name):
    folder = plugin_data_dir(tmp_path, name)

    assert folder.parent == tmp_path / "plugins"


@pytest.mark.parametrize("name", ["", "..", "/"])
def test_a_plugin_without_a_usable_name_has_no_folder(tmp_path, name):
    with pytest.raises(ValueError):
        plugin_data_dir(tmp_path, name)
    assert not (tmp_path / "plugins").exists()
