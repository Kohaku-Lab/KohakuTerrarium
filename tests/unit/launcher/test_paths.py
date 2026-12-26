"""paths: where the launcher keeps releases and settings, and finds a shipped release."""

import sys
import sysconfig

import pytest

from kohakuterrarium.launcher import paths

ARCHIVE = "kohakuterrarium-1.5.0-linux-x64-py3.13.tar.zst"


def test_the_places_an_installed_app_finds_again(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    runtime = tmp_path / "runtime"
    abi = f"cp{sys.version_info.major}{sys.version_info.minor}"
    assert paths.version_dir("1.5.1") == runtime / "versions" / "1.5.1"
    assert paths.active_pointer_path() == runtime / "active"
    assert paths.lock_path() == runtime / ".update.lock"
    assert paths.package_deps_prefix() == runtime / "package-deps" / abi
    assert paths.settings_path() == tmp_path / "app-settings.json"


@pytest.mark.parametrize("folder", ["terminal", "terminal/0123456789ab"])
def test_a_terminal_install_uses_the_runtime_it_lies_in(monkeypatch, tmp_path, folder):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other"))
    own = tmp_path / "home" / "runtime"
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(own / folder / "bootstrap"))
    assert paths.version_dir("1.5.1") == own / "versions" / "1.5.1"
    assert paths.terminal_dir() == own / "terminal"
    assert paths.settings_path() == tmp_path / "other" / "app-settings.json"
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(tmp_path / "app" / "bootstrap"))
    assert paths.runtime_dir() == tmp_path / "other" / "runtime"


def test_the_first_folder_with_an_archive_holds_the_shipped_release(
    monkeypatch, tmp_path
):
    contents = {
        "readme": "README.md",
        "manifest-only": f"{ARCHIVE}.manifest.json",
        "first": ARCHIVE,
        "second": ARCHIVE,
    }
    for folder, name in contents.items():
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).touch()
    (tmp_path / "file").touch()
    order = ["missing", "file", "readme", "manifest-only", "first", "second"]
    candidates = [tmp_path / name for name in order]
    monkeypatch.setattr(paths, "_candidate_bundled_release_dirs", lambda: candidates)
    assert paths.bundled_release_dir() == tmp_path / "first"
    del candidates[4:]
    assert paths.bundled_release_dir() is None


def test_the_environment_names_the_folder_of_the_shipped_release(monkeypatch, tmp_path):
    (tmp_path / ARCHIVE).touch()
    monkeypatch.setenv("KT_BUNDLED_RELEASE_DIR", str(tmp_path))
    assert paths.bundled_release_dir() == tmp_path


@pytest.mark.parametrize("scheme", ["osx_framework_library", "posix_prefix", "nt"])
def test_packages_go_below_the_prefix_whatever_scheme_python_prefers(
    monkeypatch, tmp_path, scheme
):
    monkeypatch.setattr(sysconfig, "get_preferred_scheme", lambda key: scheme)
    folders = paths.scheme_site_dirs(tmp_path)
    assert len(folders) == len(set(folders))
    for folder in folders:
        assert folder.is_relative_to(tmp_path) and folder.name == "site-packages"


def test_a_separate_folder_for_compiled_packages_is_kept(monkeypatch, tmp_path):
    def fedora(_scheme, vars):
        return {
            "purelib": f"{vars['base']}/lib",
            "platlib": f"{vars['platbase']}/lib64",
        }

    monkeypatch.setattr(sysconfig, "get_paths", fedora)
    folders = paths.scheme_site_dirs(tmp_path)
    assert folders == [tmp_path / "lib", tmp_path / "lib64"]
