"""Extra coverage tests for :mod:`kohakuterrarium.studio.persistence.store`.

The legacy in-memory listing helpers (``build_session_index`` /
``get_session_index`` / ``session_stats`` / ``_read_session_entry`` /
``_extract_text_preview`` / ``_max_mtime``) have been removed in
favour of the sidecar at :mod:`studio.persistence.session_index`.
This file now covers only the remaining per-session helpers in
``store.py`` — the ones that the sidecar does NOT subsume.
"""

import os
from pathlib import Path

from kohakuterrarium.studio.persistence import store as store_mod

# ── disk_usage: stat failures ───────────────────────────────


class TestDiskUsageStatFailures:
    def test_canonical_file_stat_failure_is_skipped(self, tmp_path, monkeypatch):
        good = tmp_path / "good.kohakutr"
        good.write_bytes(b"good-data")
        bad = tmp_path / "bad.kohakutr"
        bad.write_bytes(b"bad")
        monkeypatch.setattr(store_mod, "_session_dir", lambda: tmp_path)
        monkeypatch.setattr(
            store_mod, "pick_canonical_per_session", lambda d: [bad, good]
        )
        real_path_stat = Path.stat

        def _path_stat(self, *a, **k):
            if self == bad:
                raise OSError("cannot stat")
            return real_path_stat(self, *a, **k)

        monkeypatch.setattr(Path, "stat", _path_stat)
        out = store_mod.disk_usage()
        # The unreadable file contributed nothing; the good one did.
        assert out["session_bytes"] == len(b"good-data")
        assert out["total_bytes"] == len(b"good-data")

    def test_artifact_file_stat_failure_is_skipped(self, tmp_path, monkeypatch):
        session = tmp_path / "s.kohakutr"
        session.write_bytes(b"main")
        artifact_dir = tmp_path / "s.artifacts" / "generated_images"
        artifact_dir.mkdir(parents=True)
        bad = artifact_dir / "bad.png"
        bad.write_bytes(b"bad")
        good = artifact_dir / "good.png"
        good.write_bytes(b"good-image")
        monkeypatch.setattr(store_mod, "_session_dir", lambda: tmp_path)
        monkeypatch.setattr(
            store_mod, "pick_canonical_per_session", lambda _dir: [session]
        )
        real_stat = os.stat

        def _stat(path, *args, **kwargs):
            if Path(path) == bad:
                raise OSError("artifact stat failed")
            return real_stat(path, *args, **kwargs)

        monkeypatch.setattr(store_mod.os, "stat", _stat)

        out = store_mod.disk_usage()

        assert out["session_bytes"] == len(b"main")
        assert out["artifacts_bytes"] == len(b"good-image")
        assert out["total_bytes"] == len(b"main") + len(b"good-image")
