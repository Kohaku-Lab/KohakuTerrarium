"""``kt self-update``: only an install of the launcher updates itself."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.auth.accounts.kinds import LIMITED, TRUSTED
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.db import connection, ensure_migrated
from kohakuterrarium.cli import main
from kohakuterrarium.cli.install import self_update
from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.paths import (
    manifest_path,
    site_packages_dir,
    version_dir,
)
from kohakuterrarium.launcher.pointer import write_active_pointer
from kohakuterrarium.launcher.update_runner import UpdateResult


@pytest.fixture
def kt(monkeypatch, capsys):
    def run(*words) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", ["kt", "self-update", *words])
        return main(), capsys.readouterr().out

    monkeypatch.setattr(self_update, "is_launcher_install", lambda: True)
    return run


@pytest.mark.parametrize("words", [(), ("--check-only",)])
def test_another_install_is_told_how_it_is_updated(kt, monkeypatch, words):
    monkeypatch.setattr(self_update, "is_launcher_install", lambda: False)
    # The tests may run in one.
    monkeypatch.setattr(self_update, "in_container", lambda: False)
    code, said = kt(*words)
    assert code == 2 and "pip install -U kohakuterrarium" in said


@pytest.mark.parametrize(
    ("words", "step", "result", "code"),
    [
        ("--check-only", "probe_only", {"version": "9.1"}, 0),
        (
            "--check-only",
            "probe_only",
            {"version": "9.0", "skipped_reason": "up-to-date"},
            1,
        ),
        ("--check-only", "probe_only", {"ok": False, "error": "offline"}, 2),
        ("", "run_update", {"version": "9.1", "restart_required": True}, 0),
        ("", "run_update", {"version": "9.0", "skipped_reason": "up-to-date"}, 0),
        ("", "run_update", {"ok": False, "error": "no room"}, 1),
        ("--rollback", "rollback", {"version": "8.9"}, 0),
        ("--rollback", "rollback", {"ok": False, "error": "nothing older"}, 1),
    ],
)
def test_the_exit_code_and_the_words_tell_what_happened(
    kt, monkeypatch, words, step, result, code
):
    monkeypatch.setattr(
        self_update, step, lambda **_: UpdateResult(**{"ok": True} | result)
    )
    ended, said = kt(*words.split())
    assert ended == code
    assert (result.get("error") or result["version"]) in said


@pytest.mark.parametrize(
    ("accounts", "older", "told"),
    [
        ("required", {}, "2 accounts"),
        ("required", {"account_format": 4}, None),
        ("off", {}, None),
    ],
)
def test_going_back_names_the_accounts_that_lose_their_limits(
    kt, monkeypatch, accounts, older, told
):
    monkeypatch.setenv("KT_AUTH_MULTI_USER", accounts)
    ensure_migrated()
    with connection() as conn:
        for name, kind in (("ada", TRUSTED), ("tom", LIMITED), ("eva", LIMITED)):
            create_user(conn, name, "x", kind=kind, bcrypt_rounds=4)
    for version, said in (("2.2.7", older), ("3.0.0", {"account_format": 4})):
        release = version_dir(version)
        site_packages_dir(release).mkdir(parents=True)
        manifest_path(release).write_text(json.dumps({"version": version} | said))
    write_active_pointer("3.0.0")
    code, said = kt("--rollback")
    assert code == 0 and "2.2.7" in said
    assert (told in said) if told else ("limits to folders" not in said)


def test_a_dry_run_changes_nothing(kt, monkeypatch):
    target = SimpleNamespace(
        version="9.1",
        build_id="b",
        url="u",
        sha256="s",
        size_bytes=0,
        platform="linux-x64",
        py_abi="cp313",
        release_notes_url=None,
    )
    monkeypatch.setattr(self_update, "resolve_feed", lambda *_a, **_k: target)
    monkeypatch.setattr(self_update, "run_update", lambda **_: pytest.fail("updated"))
    code, said = kt("--dry-run")
    assert code == 0 and "9.1" in said


def test_an_update_of_minutes_shows_how_far_it_is(kt, monkeypatch, capsys):
    def update(progress, ahead):
        progress("download", 40.0, "58 / 145 MB")
        return UpdateResult(ok=True, version="9.1")

    monkeypatch.setattr(self_update, "run_update", update)
    monkeypatch.setattr("sys.argv", ["kt", "self-update"])
    assert main() == 0
    assert "58 / 145 MB" in capsys.readouterr().err


def test_a_channel_and_a_feed_are_remembered(kt, monkeypatch):
    monkeypatch.setattr(self_update, "run_update", lambda **_: UpdateResult(ok=True))
    assert kt("--channel", "nightly")[0] == 0
    assert kt("--feed-url", "https://my.mirror")[0] == 0
    kept = settings.load()
    assert (kept.channel, kept.feed.kind) == ("nightly", "custom")
    assert kept.feed.url == "https://my.mirror"
