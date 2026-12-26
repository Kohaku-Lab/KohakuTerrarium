"""Facts of the Android build that are written down twice."""

import re
import shutil
import tomllib

from kohakuterrarium.hosting.ending import PHONE_REQUESTS_SECONDS
from tests.helpers.scripts import ROOT, load_script

PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
APP = PROJECT["tool"]["briefcase"]["app"]["kohakuterrarium"]
JAVA = ROOT / "packaging/android/template/app/src/main/java/org/kohaku/terrarium"


def test_the_desktop_extra_and_the_launcher_take_the_same_pywebview():
    desktop = PROJECT["project"]["optional-dependencies"]["desktop"]
    pins = [
        [item for item in requires if item.startswith("pywebview")]
        for requires in (desktop, APP["requires"])
    ]
    assert pins[0] == pins[1]
    assert len(pins[0]) == 1 and "==" in pins[0][0]


def test_the_version_code_follows_the_version():
    major, minor, patch = map(int, PROJECT["project"]["version"].split("."))
    assert APP["android"]["version_code"] == f"{major}{minor:02}{patch:02}000"


def test_what_the_build_replaces_or_drops_the_audit_knows():
    postcreate = load_script("packaging/android/postcreate.py")
    audit = load_script("packaging/android/check_chaquopy_ceiling.py")
    assert set(postcreate._ANDROID_URL_REFS) == set(audit.URL_REF_PACKAGES)

    def names(packages):
        return {name.replace("-", "_") for name in packages}

    dropped = names(postcreate._ANDROID_DROP_PACKAGES)
    assert dropped <= names(audit.DROPPED_PACKAGES)


def test_the_app_is_built_with_the_api_its_service_uses():
    """``Service.onTimeout(int, int)`` exists since API 35."""
    assert int(APP["android"]["target_os_version"]) >= 35


def test_the_service_waits_longer_than_open_requests_alone():
    """Else the process may go before the server has begun to save the sessions."""
    source = (JAVA / "KohakuHostService.java").read_text(encoding="utf-8")
    waits = [int(wait) for wait in re.findall(r"_WAIT_MS = (\d+);", source)]
    assert len(waits) == 2 and min(waits) >= (PHONE_REQUESTS_SECONDS + 2) * 1000


def test_a_destroyed_activity_takes_no_late_callback():
    """Android reuses the process: a probe that answered late crashed the next start."""
    source = (JAVA / "MainActivity.java").read_text(encoding="utf-8")
    destroy = source.split("void onDestroy()")[1].split("private void setupUi()")[0]
    load = source.split("void loadFrontend(int port)")[1].split("private void ")[0]
    assert destroy.index("destroyed = true") < destroy.index("webView.destroy()")
    for handler in ("probeHandler", "mainHandler"):
        assert f"{handler}.removeCallbacksAndMessages(null)" in destroy
    assert "destroyed || isDestroyed() || webView == null" in load


def test_a_trial_shares_nothing_with_the_installed_app(tmp_path):
    """With one of these left, the trial would replace KT or take its links."""
    trial = load_script("packaging/android/trial.py")
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    words = "packaging/android/template/app/src/main/res"
    shutil.copytree(ROOT / words, tmp_path / words)
    ground = tmp_path / words / "drawable" / "kt_icon_ground.xml"
    amber = ground.read_text(encoding="utf-8")
    trial.rename(tmp_path)
    # Side by side on one home screen, the two are told apart by their colour.
    colours = [re.findall("#[0-9A-F]{6}", text) for text in (amber, ground.read_text())]
    assert len(colours[1]) == 2 and not set(colours[0]) & set(colours[1])

    text = (tmp_path / "pyproject.toml").read_text(encoding="utf-8")
    made = tomllib.loads(text)["tool"]["briefcase"]
    assert made["bundle"] != PROJECT["tool"]["briefcase"]["bundle"]
    app = made["app"]["kohakuterrarium"]
    assert app["formal_name"] != APP["formal_name"]
    links = "android_manifest_activity_extra_content"
    assert app["android"][links] != APP["android"][links]
    # Everything else is the app as it is released.
    assert app["android"]["android_abis"] == APP["android"]["android_abis"]
