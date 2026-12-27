"""Facts of the Android build that are written down twice."""

import re
import shutil
import tomllib

import pytest
import yaml

from kohakuterrarium.hosting.ending import PHONE_REQUESTS_SECONDS
from tests.helpers.scripts import ROOT, load_script

PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
APP = PROJECT["tool"]["briefcase"]["app"]["kohakuterrarium"]
JAVA = ROOT / "packaging/android/template/app/src/main/java/org/kohaku/terrarium"
PHONE_SKILL = ROOT / "src/kohakuterrarium/hosting/on_phone/skills/android/SKILL.md"


def test_the_desktop_extra_and_the_launcher_take_the_same_pywebview():
    desktop = PROJECT["project"]["optional-dependencies"]["desktop"]
    pins = [
        [item for item in requires if item.startswith("pywebview")]
        for requires in (desktop, APP["requires"])
    ]
    assert pins[0] == pins[1]
    assert len(pins[0]) == 1 and "==" in pins[0][0]


def test_the_version_code_follows_the_version():
    versions = load_script("scripts/set_pyproject_version.py")
    code = versions.android_version_code(PROJECT["project"]["version"])
    assert APP["android"]["version_code"] == code


def test_what_the_build_replaces_or_drops_the_audit_knows():
    postcreate = load_script("packaging/android/postcreate.py")
    audit = load_script("packaging/android/check_chaquopy_ceiling.py")
    assert set(postcreate._ANDROID_URL_REFS) == set(audit.URL_REF_PACKAGES)

    def names(packages):
        return {name.replace("-", "_") for name in packages}

    dropped = names(postcreate._ANDROID_DROP_PACKAGES)
    assert dropped <= names(audit.DROPPED_PACKAGES)


def test_the_service_waits_longer_than_open_requests_alone():
    """Else the process may go before the server has begun to save the sessions."""
    source = (JAVA / "KohakuHostService.java").read_text(encoding="utf-8")
    waits = [int(wait) for wait in re.findall(r"_WAIT_MS = (\d+);", source)]
    assert waits and min(waits) >= (PHONE_REQUESTS_SECONDS + 2) * 1000


def test_the_app_has_every_word_it_says_in_each_language():
    """A name that is nowhere ends the app; one that a language lacks comes in English."""
    said = set()
    for source in JAVA.glob("*.java"):
        code = source.read_text(encoding="utf-8")
        for call in re.findall(r"\b(?:Words\.of|words)\((.*)", code):
            said |= set(re.findall(r'(?<!optString\()"(\w+)"', call))
    files = list(JAVA.parents[2].parent.glob("res/values*/kohaku_words.xml"))
    known = {
        file.parent.name: set(
            re.findall(r'<string name="(\w+)"', file.read_text(encoding="utf-8"))
        )
        for file in files
    }
    assert len(known) == 6 and {"note_running", "host_starting"} <= said
    assert said <= known["values"]
    assert all(names == known["values"] for names in known.values()), known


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
    blue = ground.read_text(encoding="utf-8")
    trial.rename(tmp_path)
    # Side by side on one home screen, the two are told apart by their colour.
    colours = [re.findall("#[0-9A-F]{6}", text) for text in (blue, ground.read_text())]
    assert len(colours[1]) == 2 and not set(colours[0]) & set(colours[1])

    text = (tmp_path / "pyproject.toml").read_text(encoding="utf-8")
    made = tomllib.loads(text)["tool"]["briefcase"]
    assert made["bundle"] != PROJECT["tool"]["briefcase"]["bundle"]
    app = made["app"]["kohakuterrarium"]
    assert app["formal_name"] != APP["formal_name"]
    links = "android_manifest_activity_extra_content"
    assert app["android"][links] != APP["android"][links]
    assert int(app["android"]["version_code"]) > 20_207_000
    # Everything else is the app as it is released.
    assert app["android"]["android_abis"] == APP["android"]["android_abis"]


def test_a_later_trial_goes_over_the_one_before(tmp_path, monkeypatch):
    """Android refuses a lower code, and each trial is built from the same version."""
    trial = load_script("packaging/android/trial.py")
    codes, began = [], trial.time.time()
    for minutes in (0, 1, 60 * 24 * 365 * 30):
        root = tmp_path / str(minutes)
        shutil.copytree(
            ROOT / "packaging/android/template",
            root / "packaging/android/template",
        )
        shutil.copy(ROOT / "pyproject.toml", root)
        now = began + 60 * minutes
        monkeypatch.setattr(trial.time, "time", lambda now=now: now)
        trial.rename(root)
        made = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        app = made["tool"]["briefcase"]["app"]["kohakuterrarium"]
        codes.append(int(app["android"]["version_code"]))
    assert codes == sorted(set(codes)) and codes[-1] < 2_100_000_000


OURS = "Kohaku-Lab/KohakuTerrarium"


@pytest.mark.parametrize(
    "ref, repository, sign, trial, has_keys",
    [
        ("refs/heads/main", OURS, False, True, True),
        ("refs/heads/feat/x", OURS, False, True, False),
        ("refs/heads/feat/x", OURS, True, True, False),
        ("refs/tags/v3.0.0", OURS, False, True, False),
        ("refs/heads/main", "someone/KohakuTerrarium", False, True, False),
        ("refs/tags/v3.0.0", OURS, False, False, True),
        ("refs/heads/main", OURS, True, False, True),
        ("refs/heads/main", OURS, False, False, False),
    ],
)
def test_the_key_of_the_release_signs_a_trial_of_our_main_alone(
    ref, repository, sign, trial, has_keys
):
    text = (ROOT / ".github/workflows/android.yml").read_text(encoding="utf-8")
    job = yaml.safe_load(text)["jobs"]["build"]
    names = {
        "github.repository": repository,
        "github.ref_type": "tag" if "/tags/" in ref else "branch",
        "github.ref": ref,
        "inputs.trial": trial,
        "inputs.sign": sign,
    }

    def says(condition):
        for name, value in names.items():
            condition = condition.replace(name, repr(value))
        for theirs, ours in (("&&", "and"), ("||", "or")):
            condition = condition.replace(theirs, ours)
        return eval(re.sub(r"!(?!=)", " not ", condition))

    (signs,) = (step for step in job["steps"] if step.get("id") == "sign")
    assert bool(says(signs["if"])) is has_keys
    if trial:
        environment = job["environment"].removeprefix("${{").removesuffix("}}")
        assert says(environment.strip()) == ("release" if has_keys else "")
    # What runs before the signing is code of others too.
    others = str({**job, "steps": [step for step in job["steps"] if step is not signs]})
    assert "ANDROID_KEY" not in re.sub(r"#.*", "", others)


def test_each_process_for_code_is_in_the_manifest_with_a_name_of_its_own():
    """One that is missing never starts; two with one name would share a process."""
    host = (JAVA / "CodeHost.java").read_text("utf-8")
    prefix = re.search(r'endsWith\("(.+)" \+', host)[1]
    manifest = APP["android"]["android_manifest_application_extra_content"]
    named = re.findall(
        r'CodeService\$(\w)"\s+android:exported="false"\s+android:process="(.+)"',
        manifest,
    )
    assert [one for one, _ in named] == re.findall(r"CodeService\.(\w)\.class", host)
    assert len({process for _, process in named}) == len(named) > 1
    assert all(process == prefix + one.lower() for one, process in named)


def test_what_a_creature_on_a_phone_is_told_to_call_the_app_has():
    skill = PHONE_SKILL.read_text(encoding="utf-8")
    called = set(
        re.findall(r'jclass\("org\.kohaku\.terrarium\.(\w+)"\)\.(\w+)\(', skill)
    )
    assert {name for name, _ in called} == {"OtherApps", "Permits"}
    for name, method in called:
        java = (JAVA / f"{name}.java").read_text(encoding="utf-8")
        assert re.search(rf"^public (final )?class {name}\b", java, re.M), name
        assert re.search(rf"^    public static \w+ {method}\(", java, re.M), method
