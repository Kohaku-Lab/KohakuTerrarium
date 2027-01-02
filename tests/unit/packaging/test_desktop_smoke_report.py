"""The check of an installed app judges the report the shell writes."""

import copy

import pytest

from tests.helpers.scripts import load_script

smoke = load_script("packaging/desktop/installed_smoke.py")

_WINDOW = {"opened": True, "pageLoaded": True, "ipc": True}
HEALTHY = {
    "ok": True,
    "pageLoaded": True,
    "ipcFromAppPage": True,
    "unauthenticatedStatus": 401,
    "healthStatus": 200,
    "overlayWindow": dict(_WINDOW),
    "popoutWindow": dict(_WINDOW),
    "menu": {"built": True, "topLevel": 6, "expected": 6},
    "tray": {
        "installed": True,
        "badgeShown": True,
        "badgeCleared": True,
        "menuShown": True,
        "menuCleared": True,
    },
    "backendRestart": {
        "restarted": True,
        "pidChanged": True,
        "sameToken": True,
        "healthStatus": 200,
        "memoryMeasured": True,
    },
    "diagnostics": {"planted": True, "written": True, "hasLog": True, "leaked": False},
    "runtimeRepair": {
        "repaired": True,
        "pointerRewritten": True,
        "sameVersion": True,
        "pidChanged": True,
        "healthStatus": 200,
    },
    "windowChrome": {"painted": True},
    "summonShortcut": {"registered": True, "released": True},
    "windowHistory": {"backStaysInTheApp": True, "shellPageGoesOn": True},
}


def _problems(place: str, value) -> list[str]:
    """The problems of a healthy report with one value changed."""
    report = copy.deepcopy(HEALTHY)
    *above, last = place.split(".")
    part = report
    for key in above:
        part = part[key]
    part[last] = value
    return smoke.check_report(report)


def test_a_healthy_report_has_no_problems():
    assert smoke.check_report(HEALTHY) == []


def _wrong_values():
    for name, value in HEALTHY.items():
        if name == "windowChrome":
            continue
        yield name, None
        for key, healthy in (value if isinstance(value, dict) else {}).items():
            wrong = not healthy if isinstance(healthy, bool) else healthy + 1
            yield f"{name}.{key}", wrong


@pytest.mark.parametrize(("place", "value"), _wrong_values())
def test_each_unhealthy_value_is_one_problem(place, value):
    assert len(_problems(place, value)) == 1


def test_a_request_without_the_cookie_must_be_refused():
    (problem,) = _problems("unauthenticatedStatus", 200)
    assert "expected 401" in problem


@pytest.mark.parametrize(("build", "problems"), [(22621, 1), (19045, 0), (0, 0)])
def test_a_caption_colour_counts_only_where_windows_can_take_it(
    monkeypatch, build, problems
):
    monkeypatch.setattr(smoke, "windows_build", lambda: build)
    assert len(_problems("windowChrome.painted", False)) == problems
    assert len(_problems("windowChrome", None)) == problems
