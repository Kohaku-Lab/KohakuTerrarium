"""``auto_patch_release.py``: when a patch release is due, and its version."""

import json

import pytest


def _release(tag: str, created: str, **flags) -> dict:
    time = f"{created}T03:00:00Z"
    flags = {"isPrerelease": False, "isDraft": False} | flags
    return {"tagName": tag, "createdAt": time, "publishedAt": time, **flags}


def _nightlies(*days: int) -> list[dict]:
    return [
        _release(f"nightly-202608{day}", f"2026-08-{day}", isPrerelease=True)
        for day in days
    ]


OLD = _release("v2.1.0", "2026-08-01")
RECENT = _release("v2.1.0", "2026-08-25")
DUE = [OLD, *_nightlies(20, 21, 22)]


@pytest.fixture
def decide(outputs, tmp_path):
    def _decide(releases, *args, project="2.1.0"):
        listing = tmp_path / "releases.json"
        text = releases if isinstance(releases, str) else json.dumps(releases)
        listing.write_text(text, encoding="utf-8")
        given = ["--releases", listing, "--now", "2026-08-27T03:00:00Z"]
        given += ["--project-version", project]
        return outputs("auto_patch_release", *given, *args)

    return _decide


@pytest.mark.parametrize(
    ("releases", "project", "args", "version"),
    [
        (DUE, "2.1.0", [], "2.1.1"),
        (DUE, "2.1.0", ["--commits-since", "12"], "2.1.1"),
        (DUE, "2.2.0", [], "2.2.0"),
        (DUE, "2.0.0", [], "2.1.1"),
        (DUE, "2.0.0.dev20260601030000+abcdef0", [], "2.1.1"),
        (
            [_release("v2.2.0rc1", "2026-08-20", isPrerelease=True), *DUE],
            "2.1.0",
            [],
            "2.1.1",
        ),
        ([_release("v2.3.0", "2026-08-20", isDraft=True), *DUE], "2.1.0", [], "2.1.1"),
        (
            [RECENT, *_nightlies(26)],
            "2.1.0",
            ["--min-age-days", "1", "--min-nightlies", "0"],
            "2.1.1",
        ),
    ],
    ids=[
        *("due", "commits", "bumped-by-hand", "older-project", "nightly-project"),
        *("prerelease", "draft", "other-thresholds"),
    ],
)
def test_a_due_release_follows_the_newest_stable_one(
    decide, releases, project, args, version
):
    told = decide(releases, *args, project=project)
    assert (told["should_release"], told["next_version"]) == ("true", version)
    assert told["previous_tag"] == "v2.1.0"


@pytest.mark.parametrize(
    ("releases", "args", "reason"),
    [
        ([RECENT, *_nightlies(26, 27, 28)], [], "2d old"),
        ([OLD, *_nightlies(20, 21)], [], "only 2 nightly(s)"),
        (
            [_release("v2.1.0", "2026-08-15"), *_nightlies(10, 11, 12, 20)],
            [],
            "only 1 nightly(s)",
        ),
        ([_release("v2.1.1", "2026-08-02", isDraft=True), *DUE], [], "already"),
        (DUE, ["--commits-since", "0"], "no commits since v2.1.0"),
        (_nightlies(26, 27), [], "no stable release"),
        ("{not json", [], "no stable release"),
    ],
    ids=[
        *("recent", "few-nightlies", "nightlies-before-it", "tag-is-taken"),
        *("no-commits", "no-release", "unreadable"),
    ],
)
def test_anything_else_releases_nothing_and_says_why(decide, releases, args, reason):
    told = decide(releases, *args)
    assert (told["should_release"], told["next_version"]) == ("false", "")
    assert reason in told["reason"]
