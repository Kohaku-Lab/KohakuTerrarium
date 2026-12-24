"""Unit tests for :mod:`kohakuterrarium.packages.install`.

Local-directory installs run for real against ``tmp_path``; what git does is in
``test_update_package.py``. Every test asserts the on-disk
result: a copied tree, a ``.link`` pointer, or a clean removal.
"""

import pytest

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages import install as install_mod
from kohakuterrarium.packages import locations as loc_mod
from kohakuterrarium.packages.install import (
    install_package,
    uninstall_package,
)
from kohakuterrarium.packages.locations import LINK_SUFFIX, get_package_root, read_link


@pytest.fixture
def pkg_dir(tmp_path, monkeypatch):
    d = tmp_path / "packages"
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", d)
    return d


@pytest.fixture
def no_deps(monkeypatch):
    """Stop _install_python_deps from shelling out to pip."""
    monkeypatch.setattr(install_mod, "_install_python_deps", lambda p, **kw: None)


def _source_pkg(tmp_path, name="srcpkg", body="version: 1.0"):
    src = tmp_path / name
    (src / "creatures").mkdir(parents=True)
    (src / "kohaku.yaml").write_text(f"name: {name}\n{body}")
    return src


class TestInstallFromLocalCopy:
    def test_copy_install_creates_directory(self, pkg_dir, tmp_path, no_deps):
        src = _source_pkg(tmp_path)
        name = install_package(str(src), editable=False)
        assert name == "srcpkg"
        # The package tree was physically copied under PACKAGES_DIR.
        copied = pkg_dir / "srcpkg"
        assert copied.is_dir()
        assert (copied / "kohaku.yaml").exists()
        assert (copied / "creatures").is_dir()

    def test_name_override_applied(self, pkg_dir, tmp_path, no_deps):
        src = _source_pkg(tmp_path)
        name = install_package(str(src), editable=False, name_override="renamed")
        assert name == "renamed"
        assert (pkg_dir / "renamed").is_dir()

    @pytest.mark.parametrize("name", ["..", ".", "../other", "a/../.."])
    def test_a_manifest_cannot_name_a_folder_outside(
        self, pkg_dir, tmp_path, no_deps, name
    ):
        """Installing replaces the folder of that name: here the user's own files."""
        src = _source_pkg(tmp_path / "from")
        (src / "kohaku.yaml").write_text(f"name: {name}\n")
        (pkg_dir / "a").mkdir(parents=True)
        (tmp_path / "other").mkdir()
        (tmp_path / "other" / "keys").write_text("mine")
        for editable in (False, True):
            with pytest.raises(PackageError):
                install_package(str(src), editable=editable)
        assert (tmp_path / "other" / "keys").read_text() == "mine"
        assert sorted(path.name for path in pkg_dir.iterdir()) == ["a"]


class TestInstallFromLocalEditable:
    def test_editable_install_writes_link_pointer(self, pkg_dir, tmp_path, no_deps):
        src = _source_pkg(tmp_path)
        name = install_package(str(src), editable=True)
        assert name == "srcpkg"
        link_file = pkg_dir / f"srcpkg{LINK_SUFFIX}"
        assert link_file.exists()
        # No copied directory — just the pointer.
        assert not (pkg_dir / "srcpkg").exists()
        assert read_link("srcpkg") == src

    def test_install_replaces_prior_legacy_symlink(self, pkg_dir, tmp_path, no_deps):
        # A legacy symlink install at PACKAGES_DIR/<name> must be unlinked
        # before a fresh copy install lands.
        src = _source_pkg(tmp_path)
        pkg_dir.mkdir(parents=True, exist_ok=True)
        stale_target = tmp_path / "stale"
        stale_target.mkdir()
        link = pkg_dir / "srcpkg"
        try:
            link.symlink_to(stale_target, target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation not permitted on this platform")
        install_package(str(src), editable=False)
        # The symlink was replaced by a real copied directory.
        assert (pkg_dir / "srcpkg").is_dir()
        assert not (pkg_dir / "srcpkg").is_symlink()
        assert (pkg_dir / "srcpkg" / "kohaku.yaml").exists()

    def test_editable_replaces_prior_copy_install(self, pkg_dir, tmp_path, no_deps):
        src = _source_pkg(tmp_path)
        install_package(str(src), editable=False)
        assert (pkg_dir / "srcpkg").is_dir()
        # Switching to editable removes the copied dir, leaves a .link.
        install_package(str(src), editable=True)
        assert not (pkg_dir / "srcpkg").exists()
        assert (pkg_dir / f"srcpkg{LINK_SUFFIX}").exists()


class TestInstallErrors:
    def test_non_dir_non_url_source_raises(self, pkg_dir, no_deps):
        with pytest.raises(ValueError, match="Cannot install from"):
            install_package("/no/such/path/anywhere")


class TestUninstallPackage:
    def test_uninstall_copy_removes_directory(self, pkg_dir, tmp_path, no_deps):
        src = _source_pkg(tmp_path)
        install_package(str(src), editable=False)
        assert (pkg_dir / "srcpkg").is_dir()
        assert uninstall_package("srcpkg") is True
        assert not (pkg_dir / "srcpkg").exists()

    def test_uninstall_editable_removes_link(self, pkg_dir, tmp_path, no_deps):
        src = _source_pkg(tmp_path)
        install_package(str(src), editable=True)
        assert uninstall_package("srcpkg") is True
        assert not (pkg_dir / f"srcpkg{LINK_SUFFIX}").exists()
        # The linked source itself is untouched.
        assert src.is_dir()

    def test_uninstall_missing_package_returns_false(self, pkg_dir):
        assert uninstall_package("never_installed") is False

    def test_uninstall_legacy_symlink_unlinks_it(self, pkg_dir, tmp_path):
        # A legacy symlink-style install: PACKAGES_DIR/<name> -> real dir.
        real = tmp_path / "real_pkg"
        real.mkdir()
        link = pkg_dir / "legacy"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        try:
            link.symlink_to(real, target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation not permitted on this platform")
        assert uninstall_package("legacy") is True
        # The symlink is gone; the real target survives.
        assert not link.exists()
        assert real.is_dir()

    @pytest.mark.parametrize("named", [".", "..", "./mine", "absolute", ""])
    def test_only_what_lies_in_the_packages_folder_is_a_package(
        self, pkg_dir, tmp_path, no_deps, monkeypatch, named
    ):
        install_package(str(_source_pkg(tmp_path)), editable=False)
        mine = _source_pkg(tmp_path, "mine")
        monkeypatch.chdir(tmp_path)
        try:
            assert not uninstall_package(str(mine) if named == "absolute" else named)
        except PackageError:
            assert named == "", "the local project"
        assert (mine / "kohaku.yaml").is_file()
        assert (pkg_dir / "srcpkg" / "kohaku.yaml").is_file()


class TestPackageMadeInPlace:
    """The user wrote or cloned the package in the packages folder itself."""

    @pytest.mark.parametrize("editable", [True, False])
    def test_installing_it_keeps_it(self, pkg_dir, no_deps, editable):
        src = _source_pkg(pkg_dir, "mine")
        (src / "work.py").write_text("my work")
        assert install_package(str(src), editable=editable) == "mine"
        assert (src / "work.py").read_text() == "my work"
        assert get_package_root("mine") == src.resolve()

    @pytest.mark.parametrize("editable", [True, False])
    def test_a_part_of_it_under_its_name(self, pkg_dir, no_deps, editable):
        inner = _source_pkg(pkg_dir / "mine", "inner")
        (inner / "work.py").write_text("my work")
        install_package(str(inner), editable=editable, name_override="mine")
        assert (get_package_root("mine") / "work.py").read_text() == "my work"


def test_a_failed_clone_leaves_the_linked_package(
    pkg_dir, tmp_path, monkeypatch, no_deps
):
    def fail(*_args, **_kwargs):
        raise RuntimeError("no network")

    src = _source_pkg(tmp_path)
    pkg_dir.mkdir()
    install_package(str(src), editable=True)
    monkeypatch.setattr(install_mod.git_backend, "clone_repo", fail)
    with pytest.raises(RuntimeError):
        install_package("https://example.com/srcpkg.git")
    assert get_package_root("srcpkg") == src.resolve()


class TestEnsure:
    """``ensure(spec)`` — the idempotent install primitive (E10)."""

    def test_local_path_installs_when_missing(self, pkg_dir, tmp_path, no_deps):
        src = _source_pkg(tmp_path)
        name = install_mod.ensure(str(src))
        assert name == "srcpkg"
        assert (pkg_dir / "srcpkg").is_dir()

    def test_already_installed_is_a_no_op(
        self, pkg_dir, tmp_path, no_deps, monkeypatch
    ):
        src = _source_pkg(tmp_path)
        install_mod.ensure(str(src))
        # Poison the install path — a second ensure() must never reach it.
        monkeypatch.setattr(
            install_mod,
            "install_package_spec",
            lambda *a, **kw: pytest.fail("ensure() re-installed an installed package"),
        )
        assert install_mod.ensure(str(src)) == "srcpkg"

    def test_marketplace_spec_skips_network_when_installed(
        self, pkg_dir, tmp_path, no_deps, monkeypatch
    ):
        # Pre-install under the marketplace name, then ensure("@name@ver").
        src = _source_pkg(tmp_path, name="mkt-pkg")
        install_package(str(src), editable=False, name_override="mkt-pkg")
        monkeypatch.setattr(
            install_mod.marketplace,
            "resolve_sync",
            lambda spec: pytest.fail("ensure() hit the marketplace resolver"),
        )
        # Pinned version is documented as NOT checked by ensure().
        assert install_mod.ensure("@mkt-pkg@v9.9.9") == "mkt-pkg"

    def test_marketplace_spec_installs_when_missing(self, pkg_dir, monkeypatch):
        calls = []
        monkeypatch.setattr(
            install_mod,
            "install_package_spec",
            lambda spec, **kw: calls.append((spec, kw)) or "fresh-pkg",
        )
        assert install_mod.ensure("@fresh-pkg", deps="never") == "fresh-pkg"
        assert calls == [("@fresh-pkg", {"deps": "never"})]

    def test_git_url_name_derived_for_idempotency(
        self, pkg_dir, tmp_path, no_deps, monkeypatch
    ):
        # An installed dir matching the repo basename short-circuits.
        (pkg_dir / "myrepo").mkdir(parents=True)
        monkeypatch.setattr(
            install_mod,
            "install_package_spec",
            lambda *a, **kw: pytest.fail("ensure() re-cloned an installed repo"),
        )
        assert install_mod.ensure("https://x/myrepo.git") == "myrepo"

    def test_bad_deps_policy_rejected_before_any_work(self, pkg_dir):
        from kohakuterrarium.errors import PackageError

        with pytest.raises(PackageError, match="deps policy"):
            install_mod.ensure("@whatever", deps="sometimes")
