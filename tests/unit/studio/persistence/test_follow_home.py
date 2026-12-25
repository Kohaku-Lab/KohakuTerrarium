"""What ran comes back in a KT folder that was copied by a KT that noted no places."""

import json

import pytest
from kohakuvault import KVault

from kohakuterrarium.api.auth.accounts.kinds import pack_folders, unpack_folders
from kohakuterrarium.cli.doctor.doctor import doctor_cli
from kohakuterrarium.packages.locations import missing_links
from kohakuterrarium.studio.persistence.files.moved import follow_home
from kohakuterrarium.studio.sessions.live.registry import (
    live_sessions,
    registry_file,
)
from kohakuterrarium.utils.config_dir import config_path

OLD_HOMES = ["C:\\Users\\alice\\.kohakuterrarium", "/home/alice/.kohakuterrarium"]


@pytest.mark.parametrize("old", OLD_HOMES)
@pytest.mark.parametrize("folder", ["", "users/3"])
def test_sessions_and_gems_of_everybody_and_of_an_account(
    old, folder, tmp_path, monkeypatch
):
    user = tmp_path / "bob"
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    monkeypatch.setenv("KT_CONFIG_DIR", str(user / ".kohakuterrarium"))
    monkeypatch.delenv("KT_SESSION_DIR", raising=False)
    (user / "code").mkdir(parents=True)
    own = config_path() / folder
    (own / "sessions").mkdir(parents=True)
    mark = "\\" if "\\" in old else "/"

    def there(*parts: str) -> str:
        return mark.join([old, *filter(None, folder.split("/")), *parts])

    (config_path() / "runtime").mkdir()
    copied = KVault(str(registry_file()), table="live")
    copied.enable_auto_pack()
    for name in ("a.kohakutr", "deleted.kohakutr"):
        saved = there("sessions", name)
        row = {"path": saved, "session_dir": there("sessions"), "server": "port:1"}
        # The key is the path as the other system spells it.
        copied[saved.lower()] = {**row, "session_id": name}
    copied.close()
    (own / "sessions" / "a.kohakutr").touch()
    (user / "tools").mkdir()
    (config_path() / "packages").mkdir()
    link = config_path() / "packages" / "tools.link"
    link.write_text(old.replace(".kohakuterrarium", "tools"), encoding="utf-8")
    gem = own / "gems" / "ruby"
    gem.mkdir(parents=True)
    record = {
        "name": "Ruby",
        "session_path": there("sessions", "a.kohakutr"),
        "looks_after": [old.replace(".kohakuterrarium", "code")],
    }
    (gem / "gem.json").write_text(json.dumps(record), encoding="utf-8")

    # A look at KT before its first start here finds what is linked.
    doctor_cli()
    assert missing_links() == {}
    follow_home()
    follow_home()

    rows = live_sessions()
    now = str(own / "sessions" / "a.kohakutr")
    row = rows.get(now)
    assert row["path"] == now and row["session_dir"] == str(own / "sessions")
    # Another port than before is no reason to leave it.
    assert row["server"] is None and row["session_id"] == "a.kohakutr"
    assert [one["path"] for one in rows.rows() if one["path"] != now] == [
        there("sessions", "deleted.kohakutr")
    ]
    kept = json.loads((gem / "gem.json").read_text(encoding="utf-8"))
    assert kept["session_path"] == now
    assert kept["looks_after"] == [str(user / "code")]
    # The folders named for an account go along, those on other machines do not.
    code, away = record["looks_after"][0], "worker: /home/alice/code"
    assert unpack_folders(pack_folders([code, away])) == (str(user / "code"), away)
