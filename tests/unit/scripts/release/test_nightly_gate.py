"""``nightly_gate.py``: a commit that has its nightly is not built again."""

import json

import pytest

SHA = "abcdef0123456789abcdef0123456789abcdef01"
OTHER = "1234567890abcdef1234567890abcdef12345678"
STAMP = "20260601030000"


@pytest.mark.parametrize(
    ("published", "commit", "force", "build"),
    [
        (None, SHA, False, True),
        ("{not-json", SHA, False, True),
        ({"version": "2.1.2.dev20260905", "commit_sha": SHA}, SHA, False, False),
        ({"version": "2.1.2.dev20260905", "commit_sha": SHA}, SHA, True, True),
        ({"version": "2.1.2.dev20260905", "commit_sha": SHA}, OTHER, False, True),
        # Releases without a commit name it in the build or the version.
        ({"build_id": f"{STAMP}-abcdef0"}, SHA, False, False),
        ({"version": f"2.0.0.dev{STAMP}+abcdef0"}, SHA, False, False),
        ({"build_id": f"{STAMP}-abcdef0"}, f"{STAMP}{SHA[14:]}", False, True),
    ],
    ids=[
        *("no-manifest", "unreadable", "published", "forced", "other-commit"),
        *("build-id", "local-version", "time-like-a-commit"),
    ],
)
def test_only_a_published_commit_is_skipped(
    outputs, tmp_path, published, commit, force, build
):
    manifest = tmp_path / "nightly.json"
    if isinstance(published, dict):
        published = json.dumps({"schema": 1, "releases": [published]})
    if published is not None:
        manifest.write_text(published, encoding="utf-8")
    args = ["--manifest", manifest, "--commit-sha", commit]
    args += ["--force-rebuild", str(force).lower()]
    told = outputs("nightly_gate", *args)
    assert told["should_build"] == str(build).lower()
