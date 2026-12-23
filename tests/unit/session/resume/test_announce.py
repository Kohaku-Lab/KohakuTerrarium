"""Unit tests for :mod:`kohakuterrarium.session.resume.announce`."""

import kohakuterrarium.session.resume.announce as announce_mod


class TestAnnounceMigration:
    def test_no_candidates_silent(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setattr(announce_mod, "discover_versions", lambda p: [])
        announce_mod.announce_migration_if_needed(tmp_path / "x.kohakutr")
        out = capsys.readouterr()
        assert "upgrading" not in out.out

    def test_already_latest_silent(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setattr(
            announce_mod,
            "discover_versions",
            lambda p: [(announce_mod.MAX_SUPPORTED_VERSION, p)],
        )
        announce_mod.announce_migration_if_needed(tmp_path / "x.kohakutr")
        out = capsys.readouterr()
        assert "upgrading" not in out.out

    def test_outdated_prints(self, monkeypatch, tmp_path, capsys):
        p_old = tmp_path / "x.v1.kohakutr"
        p_new = tmp_path / "x.v2.kohakutr"
        monkeypatch.setattr(announce_mod, "discover_versions", lambda p: [(1, p_old)])
        monkeypatch.setattr(announce_mod, "MAX_SUPPORTED_VERSION", 2)
        monkeypatch.setattr(announce_mod, "path_for_version", lambda p, v: p_new)
        announce_mod.announce_migration_if_needed(p_old)
        out = capsys.readouterr()
        assert "upgrading" in out.out
