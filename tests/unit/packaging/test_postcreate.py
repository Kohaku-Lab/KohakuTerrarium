"""``postcreate.py``: what it makes of the Android project Briefcase generates."""

import json
import re

import pytest

from tests.helpers.scripts import ROOT, load_script

postcreate = load_script("packaging/android/postcreate.py")

ACTIVITY = """\
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:allowBackup="true">
        <activity android:exported="true"
            android:name=".MainActivity">
        </activity>
    </application>
</manifest>
"""
RELEASES = "https://github.com/KohakuBlueleaf/KohakuVault/releases/download"
COLLECTION = "https://github.com/Kohaku-Lab/android-dep-collection/releases/download"


@pytest.fixture
def project(tmp_path):
    """A generated project, the Java of ours and the programs of the sandbox."""
    files = {
        "app/src/main/AndroidManifest.xml": ACTIVITY,
        "app/src/main/java/org/beeware/android/MainActivity.java": "theirs",
        "app/src/main/res/xml/network_security_config.xml": "only the phone",
        "app/src/main/res/xml/file_paths.xml": "theirs",
        "template/app/src/main/res/xml/network_security_config.xml": "every address",
        "app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml": "one colour",
        "template/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml": "amber",
        "template/app/src/main/res/drawable-mdpi/kt_notice.png": "mark",
        "app/src/main/assets/sandbox/bin/arm64-v8a/old": "old",
        "app/src/main/jniLibs/arm64-v8a/libold.so": "old",
        "template/app/src/main/java/org/kohaku/terrarium/MainActivity.java": "ours",
        "template/app/src/main/java/org/kohaku/terrarium/Service.java": "ours",
        "bin/manifest.json": "{}",
        "bin/licences.json": '[{"name": "bash", "text": "GPL"}]',
        "bin/arm64-v8a/busybox": "busybox",
        "bin/arm64-v8a/libbash.so": "bash",
        "bin/x86_64/libbash.so": "bash",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _run(project, *options) -> int:
    folders = {"--generated": "app", "--template": "template", "--sandbox": "bin"}
    paths = [part for k, v in folders.items() for part in (k, str(project / v))]
    return postcreate.main([*paths, *options])


def _files(folder) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def test_the_project_gets_our_activity_and_the_programs_of_the_sandbox(project):
    assert _run(project) == 0

    main = project / "app" / "src" / "main"
    package = "org/kohaku/terrarium"
    assert _files(main / "java") == {
        f"{package}/MainActivity.java",
        f"{package}/Service.java",
    }
    # A computer in the home network has no TLS, which Briefcase's own rules refuse.
    rules = main / "res" / "xml"
    assert (rules / "network_security_config.xml").read_text() == "every address"
    assert (rules / "file_paths.xml").read_text() == "theirs"
    icon = rules.parent / "mipmap-anydpi-v26" / "ic_launcher.xml"
    assert icon.read_text() == "amber"
    assert (rules.parent / "drawable-mdpi" / "kt_notice.png").read_text() == "mark"
    manifest = (main / "AndroidManifest.xml").read_text(encoding="utf-8")
    assert 'android:name="org.kohaku.terrarium.MainActivity"' in manifest
    assert '".MainActivity"' not in manifest
    assert (main / "assets" / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    # The page stays when the phone turns dark or is turned.
    changes = re.search(r'android:configChanges="([^"]*)"', manifest)[1].split("|")
    assert {"uiMode", "orientation", "screenSize", "keyboardHidden"} <= set(changes)
    # Android starts programs only from here, and packs only these names.
    assert _files(main / "jniLibs") == {"arm64-v8a/libbash.so", "x86_64/libbash.so"}
    # and nothing is in the app twice.
    others = {"manifest.json", "licences.json", "arm64-v8a/busybox"}
    assert _files(main / "assets/sandbox/bin") == others
    # The app shows the licences of its programs and of each Java library it is built with.
    texts = json.loads((main / "assets/sandbox/bin/licences.json").read_text("utf-8"))
    named = {one["name"]: one["text"] for one in texts}
    assert named["bash"] == "GPL"
    assert "Apache License" in named["connector"]


@pytest.mark.parametrize("listed", [None, '[{"name": "bash", "text": " "}]'])
def test_programs_without_the_text_of_their_licence_fail_the_build(project, listed):
    texts = project / "bin" / "licences.json"
    texts.unlink()
    if listed:
        texts.write_text(listed, encoding="utf-8")
    assert _run(project) == 1


@pytest.mark.parametrize(
    ("gone", "options", "code"),
    [
        ("app", [], 2),
        ("template", [], 1),
        ("bin", [], 1),
        ("bin", ["--skip-sandbox-check"], 0),
    ],
)
def test_a_missing_folder_fails_the_build(project, gone, options, code):
    (project / gone).rename(project / "elsewhere")
    assert _run(project, *options) == code


@pytest.mark.parametrize(
    "manifest",
    [
        None,
        "<manifest><application/></manifest>",
        '<manifest><activity android:name=".MainActivity"/></manifest>',
    ],
    ids=["none", "no-activity", "no-application"],
)
def test_a_manifest_of_another_shape_fails_the_build(project, manifest):
    path = project / "app" / "src" / "main" / "AndroidManifest.xml"
    path.unlink()
    if manifest is not None:
        path.write_text(manifest, encoding="utf-8")
    assert _run(project) == 1


@pytest.mark.parametrize("written", ["true", "false", None])
def test_the_app_data_with_its_keys_is_never_backed_up(project, written):
    path = project / "app" / "src" / "main" / "AndroidManifest.xml"
    attribute = f'android:allowBackup="{written}"' if written else 'android:label="KT"'
    path.write_text(ACTIVITY.replace('android:allowBackup="true"', attribute))
    assert _run(project) == 0
    text = path.read_text(encoding="utf-8")
    # The Android tools refuse an attribute that is there twice.
    assert text.count("android:allowBackup") == 1
    assert '<application android:allowBackup="false"' in text


def _wheels(name: str, url: str) -> list[str]:
    return [
        f"{name} @ {url}_{abi}.whl ; platform_machine == '{machine}'"
        for abi, machine in (("arm64_v8a", "aarch64"), ("x86_64", "x86_64"))
    ]


def test_requirements_keep_only_what_android_can_install(project, monkeypatch):
    monkeypatch.setattr(postcreate, "REPO_ROOT", project)
    (project / "pyproject.toml").write_text(
        'dependencies = [\n    "kohakuvault>=1.2.3,<2",\n]\n', encoding="utf-8"
    )
    kept = ["# made by Briefcase", "fastapi>=0.115.0", "huggingface_hub>=1.0"]
    kept += ["trafilatura>=2.0.0", "openai>=2.0.0"]
    dropped = ["pymupdf>=1.24.0,<2", "GitPython>=3.1.0", "bcrypt>=4.0.0"]
    dropped += ["pywebview==6.2.1", "hf-xet>=1.4.3", "hf_xet>=1.4.3", "ddgs>=9.0.0"]
    dropped += ["primp>=1.2.3", "lxml_html_clean>=0.4.0", "lxml-html-clean"]
    replaced = ["kohakuvault[fast]>=1.2.3,<2", "rpds-py>=0.30.0"]
    path = project / "app" / "requirements.txt"
    changed = ["pydantic>=2.12.0,<3", "uvicorn[standard]>=0.34.0", "mcp>=1.30.0,<3"]
    lines = [*kept, *dropped, *changed, *replaced]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    for _ in range(2):
        assert postcreate.patch_android_requirements(project / "app") == 0
        assert path.read_text(encoding="utf-8").splitlines() == [
            *kept,
            # The one version that asks for the core of the wheel below.
            "pydantic==2.12.0",
            "uvicorn>=0.34.0",
            "mcp==1.30.0",
            *_wheels(
                "kohakuvault",
                f"{RELEASES}/v1.2.3/kohakuvault-1.2.3-cp313-cp313-android_24",
            ),
            *_wheels(
                "rpds-py",
                f"{COLLECTION}/v2026.05.25/rpds_py-0.30.0-cp313-cp313-android_24",
            ),
        ]


@pytest.mark.parametrize("name", sorted(postcreate._ANDROID_URL_REFS))
def test_every_replaced_package_becomes_one_wheel_per_processor(project, name):
    path = project / "app" / "requirements.txt"
    path.write_text(f"{name}>=0.1\n", encoding="utf-8")
    postcreate.patch_android_requirements(project / "app")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert all(line.startswith(f"{name} @ https://") for line in lines)


@pytest.mark.parametrize("name", ["kohakuvault", "karyo"])
def test_the_floor_of_our_own_library_is_read_from_the_real_project(name):
    version = postcreate._floor_in_pyproject(name)
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert version and f'"{name}>={version}' in text
