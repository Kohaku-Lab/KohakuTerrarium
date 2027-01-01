"""The updater manifest: which signed installer each system gets, under which version."""

import base64
import json
import shutil

import pytest

from tests.helpers.scripts import ROOT, load_script

tool = load_script("packaging/desktop/updater_manifest.py")
stage = load_script("packaging/desktop/stage_runtime.py")
TAURI = ROOT / "packaging" / "desktop" / "src-tauri"

WINDOWS = "KohakuTerrarium_2.3.0_x64-setup.exe"
MAC = "KohakuTerrarium_2.3.0_aarch64.app.tar.gz"


def signature(name, version="2.3.0"):
    """What ``tauri signer sign --app-version`` writes for a file."""
    version = f"\tversion:{version}" if version else ""
    lines = ["untrusted comment: signature from tauri secret key", "RUQx6L0eM"]
    lines += [f"trusted comment: timestamp:1798764368\tfile:{name}{version}", "geN71T"]
    return base64.b64encode("\n".join(lines).encode()).decode()


@pytest.fixture
def publish(tmp_path):
    """Write the manifest of the given assets, each with a signature; returns it."""

    def run(*names, unsigned=(), options=(), signed_for="2.3.0"):
        assets = tmp_path / "assets"
        assets.mkdir()
        for name in (*names, *unsigned):
            (assets / name).touch()
        for name in names:
            text = signature(name, signed_for) + "\n"
            (assets / f"{name}.sig").write_text(text, encoding="utf-8")
        out = tmp_path / "latest.json"
        base = ["--assets", str(assets), "--base-url", "https://x.test/v2.3.0/"]
        assert tool.main([*base, "--out", str(out), *options]) == 0
        return json.loads(out.read_text(encoding="utf-8"))

    return run


def test_each_system_gets_the_installer_that_can_update_it(publish):
    updaters = {
        "windows-x86_64": WINDOWS,
        "darwin-aarch64": MAC,
        "linux-x86_64": "KohakuTerrarium_2.3.0_amd64.AppImage",
        "linux-aarch64": "KohakuTerrarium_2.3.0_aarch64.AppImage",
    }
    others = ["KohakuTerrarium_2.3.0_x64_en-US.msi"]
    others += ["KohakuTerrarium_2.3.0_amd64.deb", "KohakuTerrarium-2.3.0-1.x86_64.rpm"]
    manifest = publish(*updaters.values(), unsigned=others)
    assert manifest["version"] == "2.3.0"
    assert manifest["platforms"] == {
        platform: {
            "signature": signature(name),
            "url": f"https://x.test/v2.3.0/{name}",
        }
        for platform, name in updaters.items()
    }


@pytest.mark.parametrize(
    ("signed", "unsigned", "reason"),
    [
        ([], [WINDOWS], "no signature"),
        ([], ["KohakuTerrarium_2.3.0_x64_en-US.msi"], "no updater assets"),
        ([WINDOWS, MAC.replace("2.3.0", "2.4.0")], [], "disagree"),
    ],
    ids=["unsigned", "none", "two-versions"],
)
def test_assets_nobody_should_install_are_refused(publish, signed, unsigned, reason):
    with pytest.raises(tool.ManifestError, match=reason):
        publish(*signed, unsigned=unsigned)


@pytest.mark.parametrize("signed_for", ["2.3.0", "2.3.0-dev.6", ""])
def test_a_nightly_no_installed_app_would_take_is_not_published(publish, signed_for):
    with pytest.raises(tool.ManifestError, match="signed for"):
        publish(WINDOWS, options=["--version", "2.3.0.dev7"], signed_for=signed_for)


def test_a_nightly_has_its_own_version_beside_the_one_of_its_installer(publish):
    options = ["--version", "2.3.0.dev7"]
    manifest = publish(WINDOWS, options=options, signed_for="2.3.0-dev.7")
    assert manifest["version"] == "2.3.0-dev.7"
    assert set(manifest["platforms"]) == {"windows-x86_64"}
    assert manifest["platforms"]["windows-x86_64"]["url"].endswith(WINDOWS)


@pytest.mark.parametrize(
    ("version", "semver"),
    [
        ("2.2.1", "2.2.1"),
        ("2.2.1.dev5", "2.2.1-dev.5"),
        ("2.2.1b2", "2.2.1-b.2"),
        ("2.2.1rc1", "2.2.1-rc.1"),
        ("2.2.1.post3", "2.2.1"),
        ("3.0.0rc2.dev20261230", "3.0.0-rc.1.dev.20261230"),
    ],
)
def test_the_shell_build_records_the_version_as_semver(capsys, version, semver):
    assert tool.main(["--semver", version]) == 0
    assert capsys.readouterr().out.strip() == semver


def test_a_version_without_numbers_is_refused():
    with pytest.raises(tool.ManifestError):
        tool.semver_of("latest")


def test_the_shell_checks_signatures_and_only_a_release_build_makes_them():
    base, override = (
        json.loads((TAURI / name).read_text(encoding="utf-8"))
        for name in ("tauri.conf.json", "tauri.updater.conf.json")
    )
    assert base["plugins"]["updater"]["pubkey"]
    (feed,) = base["plugins"]["updater"]["endpoints"]
    assert feed.startswith("https://") and feed.endswith("/latest.json")
    # A build without the signing key would fail with this.
    assert "createUpdaterArtifacts" not in base["bundle"]
    assert override["bundle"]["createUpdaterArtifacts"] is True


def test_a_build_that_is_tried_asks_another_address_and_keeps_the_key(tmp_path):
    conf = tmp_path / "tauri.conf.json"
    shutil.copy2(TAURI / conf.name, conf)
    before = json.loads(conf.read_text(encoding="utf-8"))
    stage.point_updates_at(conf, "http://127.0.0.1:8123/latest.json")
    after = json.loads(conf.read_text(encoding="utf-8"))
    updater = after["plugins"]["updater"]
    assert updater["endpoints"] == ["http://127.0.0.1:8123/latest.json"]
    assert updater.pop("dangerousInsecureTransportProtocol") is True
    updater["endpoints"] = before["plugins"]["updater"]["endpoints"]
    assert after == before


def test_nothing_that_is_published_asks_another_address():
    """Its users would get no update, or one of somebody else's address."""
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    uses = [line.strip() for line in text.splitlines() if "inputs.update_feed" in line]
    only_tried = "needs.meta.outputs.publish != 'true' && inputs.update_feed || ''"
    assert uses == ['--update-feed "${{ %s }}"' % only_tried]
