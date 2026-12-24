"""Unit tests for :mod:`kohakuterrarium.session.pearls.fold`."""

import pytest

from kohakuterrarium.session.pearls.fold import fold_pearls, read_pearls
from kohakuterrarium.session.pearls.record import deletion_of, image_pearl_id


def _recorded(version_id, artifact="apps/docs/a.html", **extra):
    return {
        "type": "pearl_version",
        "pearl_id": "w1",
        "version_id": version_id,
        "kind": "page",
        "title": "Plan",
        "artifact": artifact,
        "media_type": "text/html",
        "made_by": "creature",
        "change": {"kind": "made"},
        "ts": 5.0,
        **extra,
    }


def _opened(sha="a", event_id=1, **extra):
    spec = {"sha256": sha, "document_url": f"/api/sessions/s/artifacts/{sha}"}
    return {
        "type": "widget",
        "event_id": event_id,
        "widget_id": "w1",
        "renderer": "kt.app",
        "title": "Plan",
        "surface": "canvas",
        "spec": {**spec, **extra},
        "state": {"n": 1},
    }


def _patched(sha, event_id, **patch):
    spec = {"sha256": sha, "document_url": f"/api/sessions/s/artifacts/{sha}"}
    return {
        "type": "widget_update",
        "event_id": event_id,
        "widget_id": "w1",
        "patch": {"spec": spec, **patch},
    }


def _image(event_id, path, artifact, lang="png"):
    return {
        "type": "tool_result",
        "event_id": event_id,
        "canvas_preview": {
            "kind": "image",
            "file_path": path,
            "content": f"/api/sessions/s/artifacts/{artifact}",
            "lang": lang,
            "bytes": 9,
        },
    }


def test_versions_are_numbered_and_restores_name_the_version_they_bring_back():
    (pearl,) = fold_pearls(
        [
            _recorded("v1"),
            _recorded("v2", "apps/docs/b.html", change={"kind": "edited", "edits": 2}),
            _recorded("v3", change={"kind": "restored", "from": "v1"}, made_by="user"),
        ]
    )
    assert [v["number"] for v in pearl["versions"]] == [1, 2, 3]
    assert [v["change"] for v in pearl["versions"]] == [
        {"kind": "made"},
        {"kind": "edited", "edits": 2},
        {"kind": "restored", "number": 1},
    ]
    assert pearl["versions"][2]["made_by"] == "user"


def test_a_restore_of_a_version_outside_the_branch_has_no_number():
    (pearl,) = fold_pearls(
        [_recorded("v1", change={"kind": "restored", "from": "elsewhere"})]
    )
    assert pearl["versions"][0]["change"] == {"kind": "restored", "number": None}


def test_the_widget_event_and_the_record_of_one_version_count_once():
    (pearl,) = fold_pearls(
        [
            _opened("a"),
            _recorded("v1"),
            _patched("b", 7),
            _recorded("v2", "apps/docs/b.html", change={"kind": "edited", "edits": 1}),
        ]
    )
    first, second = pearl["versions"]
    assert (first["version_id"], first["ids"]) == ("v1", ["e_1", "v1"])
    assert (second["version_id"], second["ids"]) == ("v2", ["e_7", "v2"])
    assert first["recorded"] and second["recorded"]
    assert second["change"] == {"kind": "edited", "edits": 1}
    assert pearl["state"] == {"n": 1}


def test_an_older_session_is_read_from_its_widget_events():
    (pearl,) = fold_pearls(
        [
            _opened("a", data={"k": 1}),
            _patched("b", 2, title="Plan B"),
            {
                "type": "widget_update",
                "event_id": 3,
                "widget_id": "w1",
                "patch": {"title": "Plan C"},
            },
            {"type": "widget_state", "widget_id": "w1", "state": {"n": 4}},
            {"type": "widget_state", "widget_id": "other", "state": {"n": 9}},
        ]
    )
    assert pearl["title"] == "Plan C" and pearl["state"] == {"n": 4}
    first, second = pearl["versions"]
    assert first["artifact"] == "apps/docs/a.html" and first["data"] == {"k": 1}
    assert second["change"] == {"kind": "updated"}
    assert not first["recorded"] and not second["recorded"]


def test_images_of_one_path_are_versions_and_the_same_picture_again_is_not():
    pearls = fold_pearls(
        [
            _image(1, r"C:\w\圖.jpg", "canvas_images/1/x.jpg", "jpg"),
            _image(2, r"C:\w\圖.jpg", "canvas_images/1/x.jpg", "jpg"),
            _image(3, "/w/b.png", "canvas_images/2/b%20c.png"),
            _image(4, r"C:\w\圖.jpg", "canvas_images/3/x.jpg", "jpg"),
        ]
    )
    chart, other = pearls
    assert chart["pearl_id"] == image_pearl_id(r"C:\w\圖.jpg")
    assert chart["title"] == "圖.jpg" and other["title"] == "b.png"
    assert [v["ids"] for v in chart["versions"]] == [["e_1", "e_2"], ["e_4"]]
    assert chart["versions"][0]["media_type"] == "image/jpeg"
    assert other["versions"][0]["artifact"] == "canvas_images/2/b c.png"


def test_a_recorded_image_ignores_the_result_that_repeats_it():
    record = _recorded(
        "v1",
        "canvas_images/1/x.png",
        pearl_id=image_pearl_id("/w/x.png"),
        kind="image",
    )
    (pearl,) = fold_pearls([record, _image(2, "/w/x.png", "canvas_images/1/x.png")])
    assert [v["ids"] for v in pearl["versions"]] == [["v1"]]


def test_events_that_make_no_pearl_are_skipped():
    inline = _opened()
    inline["spec"] = {"sha256": "a", "html": "<p>"}
    local = _image(1, "/w/a.png", "x")
    local["canvas_preview"]["content"] = "file:///w/a.png"
    assert (
        fold_pearls(
            [
                None,
                inline,
                local,
                {"type": "tool_result", "canvas_preview": {"kind": "text"}},
                {**_opened(), "renderer": "kt.ui"},
                _recorded("v1", artifact=""),
                _patched("b", 2) | {"widget_id": "unknown"},
            ]
        )
        == []
    )


def _deleted(*artifacts):
    return {**deletion_of("w1", "page", "Plan", artifacts), "type": "pearl_version"}


A, B = "apps/docs/a.html", "apps/docs/b.html"


@pytest.mark.parametrize(
    "events, versions, deleted",
    [
        ([_recorded("v1", A), _opened("b"), _deleted(A, B)], None, ["w1"]),
        # Written again on another branch, where the first one is not seen.
        ([_deleted(A), _recorded("v1", A, carried=True)], None, ["w1"]),
        # Made again, with other content or the same.
        ([_recorded("v1", A), _deleted(A), _recorded("v2", B)], ["v2"], []),
        ([_recorded("v1", A), _deleted(A), _recorded("v2", A)], ["v2"], []),
        # What a page saves or shows after it was deleted.
        (
            [_opened("a"), _deleted(A), _patched("b", 3), _patched("", 4, title="x")],
            None,
            ["w1"],
        ),
    ],
)
def test_a_deleted_pearl_stays_away_until_it_is_made_again(events, versions, deleted):
    pearls, gone = read_pearls(events)
    ids = [[v["version_id"] for v in pearl["versions"]] for pearl in pearls]
    assert ids == ([versions] if versions else [])
    assert list(gone) == deleted
