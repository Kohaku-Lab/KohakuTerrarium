"""Facts of the Android build that are written down twice."""

import tomllib

from tests.helpers.scripts import ROOT, load_script

PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
APP = PROJECT["tool"]["briefcase"]["app"]["kohakuterrarium"]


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


def test_a_destroyed_activity_takes_no_late_callback():
    """Android reuses the process: a probe that answered late crashed the next start."""
    java = "packaging/android/template/app/src/main/java/org/kohaku/terrarium"
    source = (ROOT / java / "MainActivity.java").read_text(encoding="utf-8")
    destroy = source.split("void onDestroy()")[1].split("private void setupUi()")[0]
    load = source.split("void loadFrontend(int port)")[1].split("private void ")[0]
    assert destroy.index("destroyed = true") < destroy.index("webView.destroy()")
    for handler in ("probeHandler", "mainHandler"):
        assert f"{handler}.removeCallbacksAndMessages(null)" in destroy
    assert "destroyed || isDestroyed() || webView == null" in load
