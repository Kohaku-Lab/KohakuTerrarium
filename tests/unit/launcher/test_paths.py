"""Path-resolver behaviour for the launcher (06b layout).

Covers ``versions_dir``, ``version_dir``, ``active_pointer_path``,
``manifest_cache_dir``, ``legacy_venv_dir``, and the
``bundled_release_dir`` probe.
"""

from pathlib import Path

from kohakuterrarium.launcher import paths as _p


def test_config_home_honours_env(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    assert _p.config_home() == tmp_path


def test_runtime_layout_helpers(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    assert _p.runtime_dir() == tmp_path / "runtime"
    assert _p.versions_dir() == tmp_path / "runtime" / "versions"
    assert _p.version_dir("1.5.1") == tmp_path / "runtime" / "versions" / "1.5.1"
    assert _p.active_pointer_path() == tmp_path / "runtime" / "active"
    assert _p.manifest_cache_dir() == tmp_path / "runtime" / "manifest-cache"
    assert _p.settings_path() == tmp_path / "app-settings.json"
    assert _p.lock_path() == tmp_path / "runtime" / ".update.lock"
    assert _p.legacy_venv_dir() == tmp_path / "runtime" / "venv"


def test_a_terminal_install_uses_the_runtime_it_lies_in(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other"))
    own = tmp_path / "home" / "runtime"
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(own / "terminal" / "bootstrap"))
    assert _p.version_dir("1.5.1") == own / "versions" / "1.5.1"
    assert _p.settings_path() == tmp_path / "other" / "app-settings.json"
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(tmp_path / "app" / "bootstrap"))
    assert _p.runtime_dir() == tmp_path / "other" / "runtime"


def _place_release_tarball(parent: Path) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    (parent / "kohakuterrarium-1.5.0-linux-x64-py3.13.tar.zst").write_bytes(b"")
    return parent


class TestHasReleaseTarball:
    def test_true_when_kohakuterrarium_tarball_present(self, tmp_path):
        bundle = _place_release_tarball(tmp_path / "bundled-release")
        assert _p._has_release_tarball(bundle) is True

    def test_false_when_directory_missing(self, tmp_path):
        assert _p._has_release_tarball(tmp_path / "nope") is False

    def test_false_when_only_other_files_present(self, tmp_path):
        bundle = tmp_path / "bundled-release"
        bundle.mkdir()
        (bundle / "README.md").write_text("hi", encoding="utf-8")
        assert _p._has_release_tarball(bundle) is False

    def test_false_when_path_is_a_file(self, tmp_path):
        (tmp_path / "bundled-release").write_bytes(b"")
        assert _p._has_release_tarball(tmp_path / "bundled-release") is False


class TestBundledReleaseDir:
    def test_returns_none_when_no_candidate_has_tarball(self, monkeypatch, tmp_path):
        monkeypatch.setattr(
            _p,
            "_candidate_bundled_release_dirs",
            lambda: [tmp_path / "a", tmp_path / "b"],
        )
        assert _p.bundled_release_dir() is None

    def test_returns_first_matching_candidate(self, monkeypatch, tmp_path):
        c1 = tmp_path / "c1"
        c2 = tmp_path / "c2"
        _place_release_tarball(c2)
        monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [c1, c2])
        assert _p.bundled_release_dir() == c2

    def test_prefers_earlier_candidate(self, monkeypatch, tmp_path):
        c1 = tmp_path / "c1"
        c2 = tmp_path / "c2"
        for c in (c1, c2):
            _place_release_tarball(c)
        monkeypatch.setattr(_p, "_candidate_bundled_release_dirs", lambda: [c1, c2])
        assert _p.bundled_release_dir() == c1


class TestVersionEntrypointHelpers:
    def test_site_packages_dir(self, tmp_path):
        assert _p.site_packages_dir(tmp_path) == tmp_path / "site-packages"

    def test_manifest_path(self, tmp_path):
        assert _p.manifest_path(tmp_path) == tmp_path / "manifest.json"

    def test_python_for_is_sys_executable(self, tmp_path):
        # The launcher always uses sys.executable; version_root is
        # purely cosmetic in the signature.
        assert str(_p.python_for(tmp_path)) == _p.sys.executable


class TestPackageDepsPaths:
    def test_package_deps_prefix_is_per_abi_under_runtime(self, monkeypatch, tmp_path):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        abi = f"cp{_p.sys.version_info.major}{_p.sys.version_info.minor}"
        assert _p.package_deps_prefix() == tmp_path / "runtime" / "package-deps" / abi

    def test_scheme_site_dirs_maps_osx_framework_library_to_posix_prefix(
        self, monkeypatch
    ):
        seen = {}
        monkeypatch.setattr(
            _p.sysconfig, "get_preferred_scheme", lambda key: "osx_framework_library"
        )

        def fake_get_paths(scheme, vars=None):
            seen["scheme"] = scheme
            return {
                "purelib": "/p/lib/python3.13/site-packages",
                "platlib": "/p/lib/python3.13/site-packages",
            }

        monkeypatch.setattr(_p.sysconfig, "get_paths", fake_get_paths)
        dirs = _p.scheme_site_dirs()
        assert seen["scheme"] == "posix_prefix"
        assert dirs == [Path("/p/lib/python3.13/site-packages")]

    def test_scheme_site_dirs_leaves_other_schemes_untouched(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(
            _p.sysconfig, "get_preferred_scheme", lambda key: "posix_local"
        )

        def fake_get_paths(scheme, vars=None):
            seen["scheme"] = scheme
            return {"purelib": "/p/local/lib", "platlib": "/p/local/lib"}

        monkeypatch.setattr(_p.sysconfig, "get_paths", fake_get_paths)
        assert _p.scheme_site_dirs() == [Path("/p/local/lib")]
        assert seen["scheme"] == "posix_local"

    def test_scheme_site_dirs_keeps_distinct_purelib_and_platlib(self, monkeypatch):
        monkeypatch.setattr(
            _p.sysconfig, "get_preferred_scheme", lambda key: "posix_prefix"
        )
        monkeypatch.setattr(
            _p.sysconfig,
            "get_paths",
            lambda scheme, vars=None: {
                "purelib": "/p/lib/python3.13/site-packages",
                "platlib": "/p/lib64/python3.13/site-packages",
            },
        )
        assert _p.scheme_site_dirs() == [
            Path("/p/lib/python3.13/site-packages"),
            Path("/p/lib64/python3.13/site-packages"),
        ]

    def test_scheme_site_dirs_sets_every_home_key_for_a_prefix(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(
            _p.sysconfig, "get_preferred_scheme", lambda key: "posix_prefix"
        )

        def fake_get_paths(scheme, vars=None):
            seen["vars"] = vars
            base = vars["base"] if vars else "/default"
            return {"purelib": f"{base}/lib", "platlib": f"{base}/lib64"}

        monkeypatch.setattr(_p.sysconfig, "get_paths", fake_get_paths)
        prefix = Path("/pref")
        assert _p.scheme_site_dirs(prefix) == [
            Path("/pref/lib"),
            Path("/pref/lib64"),
        ]
        assert seen["vars"] == {key: str(prefix) for key in _p._HOME_KEYS}
        assert set(seen["vars"]) == {
            "installed_base",
            "base",
            "installed_platbase",
            "platbase",
            "prefix",
            "exec_prefix",
        }

    def test_scheme_site_dirs_defaults_pass_no_vars(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(
            _p.sysconfig, "get_preferred_scheme", lambda key: "posix_prefix"
        )

        def fake_get_paths(scheme, vars=None):
            seen["vars"] = vars
            return {"purelib": "/d/lib", "platlib": "/d/lib"}

        monkeypatch.setattr(_p.sysconfig, "get_paths", fake_get_paths)
        assert _p.scheme_site_dirs() == [Path("/d/lib")]
        assert seen["vars"] is None
