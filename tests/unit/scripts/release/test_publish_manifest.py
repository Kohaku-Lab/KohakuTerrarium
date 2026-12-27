"""``publish_manifest.py``: the feed installed apps look for updates in."""

import json

import pytest

SHA = "abcdef0123456789abcdef0123456789abcdef01"
VERSION = "2.0.0.dev20260601"


@pytest.fixture
def publish(run, tmp_path):
    """Publish these builds after ``before``; returns the releases of the feed."""

    def _publish(*builds, before=(), args=(), channel="nightly") -> list[dict]:
        built = tmp_path / "built"
        built.mkdir()
        for changes in builds:
            build = {
                "version": VERSION,
                "build_id": "20260601030000-abcdef0",
                "platform": "linux-x64",
                "py_abi": "cp313",
                "sha256": "f" * 64,
                "size_bytes": 123,
                "archive": "tar.zst",
            } | changes
            name = f"{build['platform']}.{build.pop('archive')}.manifest.json"
            (built / name).write_text(json.dumps(build), encoding="utf-8")
        previous, out = tmp_path / "previous.json", tmp_path / "nightly.json"
        previous.write_text(json.dumps({"releases": list(before)}), encoding="utf-8")
        given = ["--channel", channel, "--artifacts-dir", built, "--out", out]
        given += ["--release-url-prefix", "https://example.test/n/"]
        given += ["--previous-manifest", previous]
        assert run("publish_manifest", *given, *args) == 0
        return json.loads(out.read_text(encoding="utf-8"))["releases"]

    return _publish


def test_a_release_names_the_archive_and_checksum_of_every_system(publish):
    builds = [
        {"platform": "win-x64", "archive": "tar.gz", "commit_sha": SHA},
        {"platform": "linux-x64", "sha256": "0" * 64},
    ]
    (release,) = publish(*builds)
    assert (release["version"], release["commit_sha"]) == (VERSION, SHA)
    prefix = f"https://example.test/n/kohakuterrarium-{VERSION}"
    assert {a["platform"]: (a["url"], a["sha256"]) for a in release["artifacts"]} == {
        "linux-x64": (f"{prefix}-linux-x64-py3.13.tar.zst", "0" * 64),
        "win-x64": (f"{prefix}-win-x64-py3.13.tar.gz", "f" * 64),
    }


def test_a_release_names_the_wheels_it_is_made_of(publish, tmp_path):
    wheel = tmp_path / "kohakuterrarium-2.0.0-py3-none-any.whl"
    wheel.write_bytes(b"")
    library = {"url": "https://files.pythonhosted.org/x.whl", "sha256": "1", "size": 3}
    listed = {"wheels": [library], "session_format": 4}
    builds = ({"platform": "win-x64"} | listed, {"platform": "linux-x64"})
    (release,) = publish(*builds, args=["--wheel", wheel])
    linux, windows = release["artifacts"]
    assert "wheels" not in linux
    own, other = windows["wheels"]
    assert other == library
    # The path PyPI gives a file is the BLAKE2b-256 of it; this is the one of nothing.
    path = "0e/57/51c026e543b2e8ab2eb06099daa1d1e5df47778f7787faab45cdf12fe3a8"
    assert own["url"].endswith(f"/packages/{path}/{wheel.name}")
    assert windows["about"]["session_format"] == 4
    assert "sha256" not in windows["about"]


def test_the_feed_keeps_the_newest_releases_and_each_version_once(publish):
    before = [{"version": version} for version in (VERSION, "1.9", "1")]
    releases = publish({}, before=before, args=["--max-releases", 2])
    assert [release["version"] for release in releases] == [VERSION, "1.9"]
    assert releases[0]["artifacts"]


def test_a_candidate_stays_on_top_when_an_older_line_gets_a_release(publish, tmp_path):
    stable = tmp_path / "stable.json"
    known = {"version": "2.2.7", "build_id": "20261218"}
    stable.write_text(json.dumps({"releases": [known]}), encoding="utf-8")
    before = [{"version": "3.0.0rc1", "build_id": "20261230"}, known]
    late = {"version": "2.2.8", "build_id": "20270105"}
    releases = publish(late, before=before, args=["--previous-manifest", stable])
    assert [one["version"] for one in releases] == ["3.0.0rc1", "2.2.8", "2.2.7"]


@pytest.mark.parametrize("version", ["3.0.0rc1", "3.0.0b2", VERSION, "3.0.0rc2.dev1"])
def test_the_list_of_stable_takes_no_prerelease(publish, tmp_path, version):
    with pytest.raises(SystemExit, match="prerelease"):
        publish({"version": version}, channel="stable")
    assert not (tmp_path / "nightly.json").exists()


def test_macos_files_that_come_later_complete_their_release_where_it_stands(publish):
    """Put on top, the older release would be offered to everybody as the newest."""

    def release(version, build_id, *artifacts):
        artifacts = [{"platform": name, "py_abi": "cp313"} for name in artifacts]
        return {"version": version, "build_id": build_id, "artifacts": artifacts}

    before = [
        release("9", "20260602030000-b", "linux-x64"),
        release(VERSION, "20260601030000-abcdef0", "linux-x64"),
        release("1", "20260529-094832-c", "linux-x64"),
    ]
    releases = publish({}, {"platform": "macos-arm64"}, before=before)
    assert [one["version"] for one in releases] == ["9", VERSION, "1"]
    assert [len(one["artifacts"]) for one in releases] == [1, 2, 1]


@pytest.mark.parametrize(
    ("builds", "reason"),
    [
        ([], "no sidecars"),
        ([{"commit_sha": SHA}, {"platform": "x", "commit_sha": "1" * 40}], "commit"),
        ([{}, {"platform": "x", "version": "2.0.1"}], "multiple versions"),
    ],
    ids=["nothing", "two-commits", "two-versions"],
)
def test_builds_that_are_not_one_release_are_refused(publish, builds, reason):
    with pytest.raises(SystemExit, match=reason):
        publish(*builds)
