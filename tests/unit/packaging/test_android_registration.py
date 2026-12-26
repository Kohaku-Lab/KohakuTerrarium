"""The proof for the Android Developer Console: which app, which key, who sees it."""

import re
import tomllib

import pytest
import yaml

from tests.helpers.scripts import ROOT, load_script

registration = load_script("packaging/android/registration.py")
WORKFLOW = yaml.safe_load(
    (ROOT / ".github/workflows/android-registration.yml").read_text(encoding="utf-8")
)
(JOB,) = WORKFLOW["jobs"].values()
# YAML reads the key ``on`` as true.
STARTS = WORKFLOW[True]
PACKAGE = "com.kohaku.terrarium.kohakuterrarium"
SNIPPET = "DPAW2Z2OZAAACAAAAAAAAAAAAA"


def test_the_names_to_register_are_those_of_kt_and_its_trial():
    trial = load_script("packaging/android/trial.py")
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    renamed = text
    for pattern, new in trial.CHANGES.items():
        renamed = re.sub(pattern, new, renamed, flags=re.MULTILINE)
    names = set()
    for project in (text, renamed):
        briefcase = tomllib.loads(project)["tool"]["briefcase"]
        names |= {f"{briefcase['bundle']}.{app}" for app in briefcase["app"]}
    offered = STARTS["workflow_dispatch"]["inputs"]["package"]
    assert offered["type"] == "choice" and set(offered["options"]) == names


def test_only_the_signing_step_sees_the_key_and_only_on_our_main():
    assert set(STARTS) == {"workflow_dispatch"}
    assert set(JOB["if"].split(" && ")) == {
        "github.ref == 'refs/heads/main'",
        "github.repository == 'Kohaku-Lab/KohakuTerrarium'",
    }
    seeing = [step.get("id") for step in JOB["steps"] if "secrets." in str(step)]
    assert seeing == ["sign"]
    # GitHub writes an expression into the script itself: a snippet would run there.
    assert not any("${{" in step.get("run", "") for step in JOB["steps"])


GOOD = f"package: name='{PACKAGE}' versionCode='1' versionName='1.0'\n"
SIGNED = f"Signer #1 certificate SHA-256 digest: {registration.CERTIFICATE}\n"
OTHER = "Signer #2 certificate SHA-256 digest: " + "ab" * 32 + "\n"


@pytest.mark.parametrize(
    "badging, signers, held, wrong",
    [
        (GOOD, SIGNED, SNIPPET, ""),
        (GOOD.replace("kohaku.t", "other.t"), SIGNED, SNIPPET, "package name"),
        (GOOD, OTHER, SNIPPET, "signed by"),
        (GOOD, SIGNED + OTHER, SNIPPET, "signed by"),
        (GOOD, "", SNIPPET, "signed by"),
        (GOOD, SIGNED, SNIPPET + "\n", "snippet"),
        (GOOD, SIGNED, None, "snippet"),
        (GOOD + "uses-permission: name='a.INTERNET'\n", SIGNED, SNIPPET, "permissions"),
        (GOOD + "application-debuggable\n", SIGNED, SNIPPET, "debug"),
    ],
)
def test_an_apk_the_console_would_refuse_is_not_offered(
    monkeypatch, badging, signers, held, wrong
):
    monkeypatch.setenv("PACKAGE", PACKAGE)
    monkeypatch.setenv("SNIPPET", f" {SNIPPET}\n")
    found = registration.faults(badging, signers, held and held.encode())
    assert len(found) == bool(wrong) and wrong in "".join(found)


@pytest.mark.parametrize("snippet", ["", "  \n", "two\nlines", "Schnipsel\u00e4"])
def test_a_snippet_that_was_copied_wrong_ends_the_run(monkeypatch, snippet):
    monkeypatch.setenv("PACKAGE", PACKAGE)
    monkeypatch.setenv("SNIPPET", snippet)
    with pytest.raises(SystemExit):
        registration.asked()
