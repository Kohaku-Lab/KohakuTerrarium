"""What the page learns of the packages that add to it."""

from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app


def test_listing_reports_contributions_enable_state_and_dev_url(
    ui_package, monkeypatch, reset_service
):
    ui_package("alpha")
    ui_package("broken", ui={"entry": "../x.js"})
    monkeypatch.setenv("KT_UI_DEV", "alpha=http://localhost:5174/src/index.js, junk")
    with TestClient(create_app()) as client:
        packages = client.get("/api/extensions/ui").json()["packages"]
    listing = {p["package"]: p for p in packages}
    alpha = listing["alpha"]
    assert alpha["enabled"] is True
    assert alpha["choice"] is None
    assert alpha["dev_url"] == "http://localhost:5174/src/index.js"
    assert [c["owner"] for c in alpha["contributes"]] == [
        "package:alpha",
        "plugin:counter",
    ]
    assert alpha["has_handler"] and alpha["has_api"]
    assert listing["broken"]["enabled"] is False
    assert "without '..'" in listing["broken"]["error"]


def test_listing_shows_a_declared_voice_recognizer(ui_package, reset_service):
    ui_package(
        "ear",
        ui={
            "contributes": [
                {"kind": "voice-recognizer", "id": "tiny", "label": "TinyASR"}
            ]
        },
    )
    with TestClient(create_app()) as client:
        packages = client.get("/api/extensions/ui").json()["packages"]
    [record] = [p for p in packages if p["package"] == "ear"]
    assert record["error"] == ""
    [contribution] = record["contributes"]
    assert contribution["kind"] == "voice-recognizer"
    assert contribution["label"] == "TinyASR"
    assert contribution["owner"] == "package:ear"
