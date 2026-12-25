"""``kt self-update``: only an install of the launcher updates itself."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.cli import main
from kohakuterrarium.cli.install import self_update
from kohakuterrarium.launcher import settings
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


def test_a_channel_and_a_feed_are_remembered(kt, monkeypatch):
    monkeypatch.setattr(self_update, "run_update", lambda **_: UpdateResult(ok=True))
    assert kt("--channel", "nightly")[0] == 0
    assert kt("--feed-url", "https://my.mirror")[0] == 0
    kept = settings.load()
    assert (kept.channel, kept.feed.kind) == ("nightly", "custom")
    assert kept.feed.url == "https://my.mirror"
