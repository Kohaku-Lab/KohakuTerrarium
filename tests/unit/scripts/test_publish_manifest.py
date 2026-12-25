import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "publish_manifest.py"


def _write_sidecar(
    artifacts_dir: Path,
    *,
    platform: str,
    commit_sha: str | None = "abcdef0123456789abcdef0123456789abcdef01",
    suffix: str = ".tar.zst",
):
    payload = {
        "schema": 1,
        "name": "kohakuterrarium",
        "version": "2.0.0.dev20260601030000+abcdef0",
        "build_id": "20260601030000-abcdef0",
        "channel": "nightly",
        "platform": platform,
        "py_abi": "cp313",
        "sha256": "f" * 64,
        "size_bytes": 123,
    }
    if commit_sha is not None:
        payload["commit_sha"] = commit_sha
    path = artifacts_dir / f"kohakuterrarium-{platform}{suffix}.manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")


def _publish(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    artifacts_dir.mkdir()
    out = tmp_path / "nightly.json"
    cmd = [
        sys.executable,
        str(SCRIPT),
        "--channel",
        "nightly",
        "--release-url-prefix",
        "https://example.test/nightly-20260601",
        "--artifacts-dir",
        str(artifacts_dir),
        "--release-notes-url",
        "https://example.test/notes",
        "--out",
        str(out),
    ]
    return artifacts_dir, out, cmd


def test_preserves_common_commit_sha(tmp_path):
    artifacts_dir, out, cmd = _publish(tmp_path)
    _write_sidecar(artifacts_dir, platform="linux-x64")
    _write_sidecar(artifacts_dir, platform="win-x64")

    subprocess.run(cmd, cwd=REPO_ROOT, check=True, capture_output=True, text=True)

    release = json.loads(out.read_text(encoding="utf-8"))["releases"][0]
    assert release["commit_sha"] == "abcdef0123456789abcdef0123456789abcdef01"


def test_artifact_urls_follow_the_archive_beside_each_sidecar(tmp_path):
    """CI publishes zstd; a .tar.gz mirror (or a local staging) gets .tar.gz URLs."""
    artifacts_dir, out, cmd = _publish(tmp_path)
    _write_sidecar(artifacts_dir, platform="linux-x64")
    _write_sidecar(artifacts_dir, platform="win-x64", suffix=".tar.gz")

    subprocess.run(cmd, cwd=REPO_ROOT, check=True, capture_output=True, text=True)

    urls = {
        a["platform"]: a["url"]
        for a in json.loads(out.read_text(encoding="utf-8"))["releases"][0]["artifacts"]
    }
    assert urls["linux-x64"].endswith("-linux-x64-py3.13.tar.zst")
    assert urls["win-x64"].endswith("-win-x64-py3.13.tar.gz")


def test_macos_files_that_come_later_complete_their_release_where_it_stands(tmp_path):
    """Put on top, the older release would be offered to everybody as the newest."""
    artifacts_dir, out, cmd = _publish(tmp_path)
    _write_sidecar(artifacts_dir, platform="linux-x64")
    subprocess.run(cmd, cwd=REPO_ROOT, check=True, capture_output=True, text=True)
    feed = json.loads(out.read_text(encoding="utf-8"))
    newer = {**feed["releases"][0], "version": "9", "build_id": "20260602030000-b"}
    older = {**feed["releases"][0], "version": "1", "build_id": "20260529-094832-c"}
    feed["releases"] = [newer, *feed["releases"], older]
    previous = tmp_path / "previous.json"
    previous.write_text(json.dumps(feed), encoding="utf-8")

    _write_sidecar(artifacts_dir, platform="macos-arm64")
    cmd += ["--previous-manifest", str(previous)]
    subprocess.run(cmd, cwd=REPO_ROOT, check=True, capture_output=True, text=True)

    releases = json.loads(out.read_text(encoding="utf-8"))["releases"]
    assert [len(r["artifacts"]) for r in releases] == [1, 2, 1]
    assert (releases[0]["version"], releases[2]["version"]) == ("9", "1")


def test_missing_commit_sha_remains_compatible(tmp_path):
    artifacts_dir, out, cmd = _publish(tmp_path)
    _write_sidecar(artifacts_dir, platform="linux-x64", commit_sha=None)

    subprocess.run(cmd, cwd=REPO_ROOT, check=True, capture_output=True, text=True)

    release = json.loads(out.read_text(encoding="utf-8"))["releases"][0]
    assert "commit_sha" not in release


def test_mixed_commit_shas_fail_clearly(tmp_path):
    artifacts_dir, _, cmd = _publish(tmp_path)
    _write_sidecar(
        artifacts_dir,
        platform="linux-x64",
        commit_sha="abcdef0123456789abcdef0123456789abcdef01",
    )
    _write_sidecar(
        artifacts_dir,
        platform="win-x64",
        commit_sha="1234567890abcdef1234567890abcdef12345678",
    )

    result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)

    assert result.returncode != 0
    assert "sidecars span multiple commit SHAs" in result.stderr
