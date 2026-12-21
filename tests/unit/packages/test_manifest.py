"""Unit tests for :mod:`kohakuterrarium.packages.manifest`.

Covers manifest IO, structural validation, dependency-install hooks
(subprocess stubbed) and the framework-hints reader.
"""

import importlib.util
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from kohakuterrarium.errors import PackageError
from kohakuterrarium.launcher import sidecar
from kohakuterrarium.launcher import paths as launcher_paths
from kohakuterrarium.packages import manifest as man_mod
from kohakuterrarium.packages.manifest import (
    _force_rmtree,
    _install_python_deps,
    _load_manifest,
    _validate_package,
    get_package_framework_hints,
)


class TestLoadManifest:
    def test_reads_kohaku_yaml(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text("name: alpha\nversion: '2.0'\nfoo: bar")
        data = _load_manifest(tmp_path)
        assert data["name"] == "alpha"
        assert data["version"] == "2.0"
        assert data["foo"] == "bar"

    def test_falls_back_to_yml_extension(self, tmp_path):
        (tmp_path / "kohaku.yml").write_text("name: beta")
        assert _load_manifest(tmp_path)["name"] == "beta"

    def test_no_manifest_returns_dir_name(self, tmp_path):
        pkg = tmp_path / "no_manifest_pkg"
        pkg.mkdir()
        # Missing manifest → synthesised {name: <dirname>}.
        assert _load_manifest(pkg) == {"name": "no_manifest_pkg"}

    def test_empty_manifest_file_returns_empty_dict(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text("")
        # yaml.safe_load("") is None → coerced to {}.
        assert _load_manifest(tmp_path) == {}


class TestValidatePackage:
    """``_validate_package`` warns (and only warns) for an empty package.

    The single observable behaviour is the warning call, so each test
    spies on ``logger.warning`` and asserts whether it fired.
    """

    def _warn_spy(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            man_mod.logger, "warning", lambda msg, **kw: calls.append(msg)
        )
        return calls

    def test_creatures_dir_passes_silently(self, tmp_path, monkeypatch):
        calls = self._warn_spy(monkeypatch)
        (tmp_path / "creatures").mkdir()
        _validate_package(tmp_path, "p")
        assert calls == []

    def test_terrariums_dir_passes_silently(self, tmp_path, monkeypatch):
        calls = self._warn_spy(monkeypatch)
        (tmp_path / "terrariums").mkdir()
        _validate_package(tmp_path, "p")
        assert calls == []

    def test_manifest_extension_modules_pass(self, tmp_path, monkeypatch):
        calls = self._warn_spy(monkeypatch)
        (tmp_path / "kohaku.yaml").write_text("name: p\ntools:\n  - name: t")
        _validate_package(tmp_path, "p")
        assert calls == []

    def test_llm_backends_only_package_passes(self, tmp_path, monkeypatch):
        calls = self._warn_spy(monkeypatch)
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\nllm_backends:\n  - name: b\n    module: m\n    class: C"
        )
        _validate_package(tmp_path, "p")
        assert calls == []

    def test_empty_package_warns(self, tmp_path, monkeypatch):
        calls = self._warn_spy(monkeypatch)
        # No creatures/, no terrariums/, no manifest extension modules.
        _validate_package(tmp_path, "hollow")
        assert len(calls) == 1
        assert "no creatures" in calls[0].lower()


class TestInstallPythonDeps:
    def test_manifest_deps_invoke_this_interpreters_pip(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests\n  - httpx"
        )
        calls = []
        monkeypatch.setattr(
            man_mod.subprocess,
            "run",
            lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        )
        _install_python_deps(tmp_path)
        # ``sys.executable -m pip`` — a bare PATH ``pip`` may belong to
        # a different interpreter entirely.
        assert calls == [[sys.executable, "-m", "pip", "install", "requests", "httpx"]]

    def test_requirements_txt_invokes_pip(self, tmp_path, monkeypatch):
        (tmp_path / "requirements.txt").write_text("rich\n")
        calls = []
        monkeypatch.setattr(
            man_mod.subprocess,
            "run",
            lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        )
        _install_python_deps(tmp_path)
        assert [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-r",
            str(tmp_path / "requirements.txt"),
        ] in calls

    def test_no_deps_no_subprocess(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text("name: p")
        called = []
        monkeypatch.setattr(
            man_mod.subprocess, "run", lambda *a, **kw: called.append(a)
        )
        _install_python_deps(tmp_path)
        # No deps, no requirements.txt → pip never invoked.
        assert called == []

    def test_deps_never_skips_pip_entirely(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text("name: p\npython_dependencies:\n  - x")
        (tmp_path / "requirements.txt").write_text("y\n")
        called = []
        monkeypatch.setattr(
            man_mod.subprocess, "run", lambda *a, **kw: called.append(a)
        )
        _install_python_deps(tmp_path, deps="never")
        # Declared deps present, but the policy says hands off.
        assert called == []

    def test_unknown_policy_raises_before_pip(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text("name: p\npython_dependencies:\n  - x")
        called = []
        monkeypatch.setattr(
            man_mod.subprocess, "run", lambda *a, **kw: called.append(a)
        )
        with pytest.raises(PackageError, match="deps policy"):
            _install_python_deps(tmp_path, deps="ask")
        assert called == []

    def test_dep_install_failure_raises_package_error(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text("name: p\npython_dependencies:\n  - x")

        def boom(cmd, **kw):
            raise subprocess.CalledProcessError(1, cmd, stderr=b"boom")

        monkeypatch.setattr(man_mod.subprocess, "run", boom)
        # Failures used to downgrade to a warning — the package looked
        # installed but its imports exploded later. Now it's typed +
        # actionable, with pip's stderr included.
        with pytest.raises(PackageError, match="boom"):
            _install_python_deps(tmp_path)

    def _pipless(self, monkeypatch, tmp_path, *, uv, ensurepip_ok=True):
        (tmp_path / "kohaku.yaml").write_text("name: p\npython_dependencies:\n  - x")
        monkeypatch.delenv("KT_PYTHON", raising=False)
        monkeypatch.setattr(man_mod, "python_command", lambda: ["py"])
        monkeypatch.setattr(man_mod.shutil, "which", lambda name: uv)
        calls = []
        has_pip = []

        def run(cmd, **kw):
            calls.append(cmd)
            if "ensurepip" in cmd:
                if not ensurepip_ok:
                    raise subprocess.CalledProcessError(1, cmd, stderr=b"nope")
                has_pip.append(True)
            elif cmd[:3] == ["py", "-m", "pip"] and not has_pip:
                raise subprocess.CalledProcessError(
                    1, cmd, stderr=b"No module named pip"
                )
            return subprocess.CompletedProcess(cmd, 0)

        monkeypatch.setattr(man_mod.subprocess, "run", run)
        return calls

    def test_pipless_interpreter_installs_through_uv(self, tmp_path, monkeypatch):
        calls = self._pipless(monkeypatch, tmp_path, uv="/bin/uv")
        _install_python_deps(tmp_path)
        assert calls[-1] == ["/bin/uv", "pip", "install", "--python", "py", "x"]
        assert not any("ensurepip" in c for c in calls)

    def test_pipless_interpreter_without_uv_bootstraps_pip(self, tmp_path, monkeypatch):
        calls = self._pipless(monkeypatch, tmp_path, uv=None)
        _install_python_deps(tmp_path)
        assert calls[1] == ["py", "-m", "ensurepip", "--default-pip"]
        assert calls[2] == ["py", "-m", "pip", "install", "x"]

    def test_pipless_interpreter_that_cannot_bootstrap_says_so(
        self, tmp_path, monkeypatch
    ):
        self._pipless(monkeypatch, tmp_path, uv=None, ensurepip_ok=False)
        with pytest.raises(PackageError, match="no pip"):
            _install_python_deps(tmp_path)

    def test_other_pip_failures_do_not_fall_back(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text("name: p\npython_dependencies:\n  - x")
        calls = []

        def boom(cmd, **kw):
            calls.append(cmd)
            raise subprocess.CalledProcessError(1, cmd, stderr=b"resolver failed")

        monkeypatch.setattr(man_mod.subprocess, "run", boom)
        with pytest.raises(PackageError, match="resolver failed"):
            _install_python_deps(tmp_path)
        assert len(calls) == 1

    def test_requirements_failure_raises_package_error(self, tmp_path, monkeypatch):
        (tmp_path / "requirements.txt").write_text("x\n")

        def boom(cmd, **kw):
            raise subprocess.CalledProcessError(1, cmd, stderr=b"reqfail")

        monkeypatch.setattr(man_mod.subprocess, "run", boom)
        with pytest.raises(PackageError, match="reqfail"):
            _install_python_deps(tmp_path)

    def test_pip_install_serializes_concurrent_calls(self, monkeypatch):
        release = threading.Event()
        state = {"active": 0, "max": 0}
        lock = threading.Lock()
        calls = []

        def run(cmd, **kw):
            with lock:
                state["active"] += 1
                state["max"] = max(state["max"], state["active"])
                calls.append(cmd)
            try:
                assert release.wait(5)
            finally:
                with lock:
                    state["active"] -= 1
            return subprocess.CompletedProcess(cmd, 0)

        monkeypatch.setattr(man_mod, "is_launcher_install", lambda: False)
        monkeypatch.setattr(man_mod.subprocess, "run", run)
        errors = []

        def worker():
            try:
                man_mod._pip_install(["x"], what="t")
            except BaseException as exc:
                errors.append(exc)

        first = threading.Thread(target=worker)
        first.start()
        deadline = time.monotonic() + 5
        while not calls and time.monotonic() < deadline:
            time.sleep(0.01)
        assert calls, "first _pip_install never reached the pip subprocess"
        second = threading.Thread(target=worker)
        second.start()
        time.sleep(0.05)
        assert state["max"] == 1
        assert state["active"] == 1
        release.set()
        first.join(5)
        second.join(5)
        assert not first.is_alive() and not second.is_alive()
        assert errors == []
        assert len(calls) == 2
        assert state["max"] == 1


class TestRedirectedInstall:
    @staticmethod
    def _release_site(path: Path, dists=(("demo-shipped", "1.0.0"),)) -> Path:
        for name, version in dists:
            distinfo = path / f"{name.replace('-', '_')}-{version}.dist-info"
            distinfo.mkdir(parents=True, exist_ok=True)
            (distinfo / "METADATA").write_text(
                f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n",
                encoding="utf-8",
            )
        return path

    def _launcher_env(
        self,
        monkeypatch,
        tmp_path,
        *,
        site_dirs=None,
        deps_dirs=None,
        release_site=None,
        prefix=None,
    ):
        blocker = tmp_path / "blocker"
        blocker.write_text("not a dir", encoding="utf-8")
        payload = {
            "site_dirs": (
                site_dirs if site_dirs is not None else [str(blocker / "site")]
            ),
            "prefix": prefix if prefix is not None else str(tmp_path / "prefix"),
            "deps_dirs": (
                deps_dirs
                if deps_dirs is not None
                else [
                    str(d) for d in launcher_paths.scheme_site_dirs(tmp_path / "prefix")
                ]
            ),
            "release_site": (
                release_site
                if release_site is not None
                else str(self._release_site(tmp_path / "release-site"))
            ),
        }
        monkeypatch.setattr(man_mod, "is_launcher_install", lambda: True)
        monkeypatch.setattr(man_mod, "_probe_environment", lambda python: payload)
        return payload

    @staticmethod
    def _capture(monkeypatch):
        calls = []
        constraints = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            if "-c" in cmd:
                constraints.append(
                    Path(cmd[cmd.index("-c") + 1]).read_text(encoding="utf-8")
                )
            return subprocess.CompletedProcess(cmd, 0)

        monkeypatch.setattr(man_mod.subprocess, "run", run)
        return calls, constraints

    def test_non_launcher_keeps_todays_command(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests\n  - httpx"
        )
        monkeypatch.setattr(man_mod, "is_launcher_install", lambda: False)
        monkeypatch.setattr(
            man_mod,
            "_probe_environment",
            lambda python: pytest.fail("non-launcher installs must not probe"),
        )
        monkeypatch.setattr(
            man_mod, "_probe_writable", lambda *a, **k: pytest.fail("no probe")
        )
        calls, _ = self._capture(monkeypatch)
        _install_python_deps(tmp_path)
        assert [cmd for cmd, _ in calls] == [
            [sys.executable, "-m", "pip", "install", "requests", "httpx"]
        ]

    def test_redirected_install_uses_prefix_and_release_constraints(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests"
        )
        release = self._release_site(
            tmp_path / "release-site",
            (("demo-shipped", "1.0.0"), ("other-lib", "3.2.1")),
        )
        payload = self._launcher_env(monkeypatch, tmp_path, release_site=str(release))
        calls, constraints = self._capture(monkeypatch)

        _install_python_deps(tmp_path)

        assert len(calls) == 1
        cmd = calls[0][0]
        assert cmd[:4] == [sys.executable, "-m", "pip", "install"]
        assert cmd[4:6] == ["--prefix", payload["prefix"]]
        assert cmd[6] == "-c"
        assert cmd[8:] == ["requests"]
        assert set(constraints[0].splitlines()) == {
            "demo-shipped==1.0.0",
            "other-lib==3.2.1",
        }

    def test_requirements_txt_also_gets_prefix_and_constraints(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "requirements.txt").write_text("rich\n")
        payload = self._launcher_env(monkeypatch, tmp_path)
        calls, constraints = self._capture(monkeypatch)

        _install_python_deps(tmp_path)

        cmd = calls[0][0]
        assert cmd[4:7] == ["--prefix", payload["prefix"], "-c"]
        assert cmd[-2:] == ["-r", str(tmp_path / "requirements.txt")]
        assert constraints[0].splitlines() == ["demo-shipped==1.0.0"]

    def test_writable_site_skips_redirect(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests"
        )
        writable = tmp_path / "writable-site"
        writable.mkdir()
        self._launcher_env(monkeypatch, tmp_path, site_dirs=[str(writable)])
        calls, _ = self._capture(monkeypatch)

        _install_python_deps(tmp_path)

        assert [cmd for cmd, _ in calls] == [
            [sys.executable, "-m", "pip", "install", "requests"]
        ]

    def test_probe_does_not_create_a_missing_default_site(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests"
        )
        missing = tmp_path / "missing" / "site-packages"
        self._launcher_env(monkeypatch, tmp_path, site_dirs=[str(missing)])
        calls, _ = self._capture(monkeypatch)

        _install_python_deps(tmp_path)

        assert not missing.exists()
        assert [cmd for cmd, _ in calls] == [
            [sys.executable, "-m", "pip", "install", "requests"]
        ]

    def test_unwritable_deps_dirs_raise_before_pip(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests"
        )
        blocker = tmp_path / "blocker"
        blocker.write_text("not a dir", encoding="utf-8")
        self._launcher_env(monkeypatch, tmp_path, deps_dirs=[str(blocker / "deps")])
        calls, _ = self._capture(monkeypatch)

        with pytest.raises(PackageError) as caught:
            _install_python_deps(tmp_path)

        message = str(caught.value)
        assert "not writable" in message
        assert "cannot be written either" in message
        assert str(man_mod.config_home()) in message
        assert calls == []

    def test_missing_release_site_raises_before_pip(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests"
        )
        self._launcher_env(monkeypatch, tmp_path, release_site="")
        calls, _ = self._capture(monkeypatch)

        with pytest.raises(PackageError, match="could not locate the active") as caught:
            _install_python_deps(tmp_path)
        assert calls == []
        assert "its Python dependencies are not" in str(caught.value)

    def test_resolution_impossible_raises_conflict_error(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - demo-lib==2.0.0"
        )
        self._launcher_env(monkeypatch, tmp_path)
        stderr = (
            b"ERROR: Cannot install demo-lib==2.0.0 because these package versions "
            b"have conflicting dependencies.\n"
            b"The conflict is caused by:\n"
            b"    demo-lib 2.0.0 depends on demo-shipped>=2.0\n"
            b"    The user requested (constraint) demo-shipped==1.0.0\n"
            b"ERROR: ResolutionImpossible: for help visit https://pip.pypa.io/\n"
        )

        def run(cmd, **kw):
            raise subprocess.CalledProcessError(1, cmd, stderr=stderr)

        monkeypatch.setattr(man_mod.subprocess, "run", run)
        with pytest.raises(PackageError) as caught:
            _install_python_deps(tmp_path)

        message = str(caught.value)
        assert message.startswith(
            "Dependency install failed (python_dependencies in kohaku.yaml): it needs "
            "a different version of a library that KohakuTerrarium "
        )
        assert (
            "The package files are installed but its Python dependencies are not. "
            "Update KohakuTerrarium, or use a package " in message
        )
        assert "Nothing was installed" not in message
        assert "The conflict is caused by" in message
        assert "demo-shipped==1.0.0" in message

    def test_uv_no_solution_also_raises_conflict_error(self, tmp_path, monkeypatch):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - demo-lib==2.0.0"
        )
        self._launcher_env(monkeypatch, tmp_path)
        stderr = (
            b"No solution found when resolving dependencies:\n  demo-shipped==1.0.0"
        )

        def run(cmd, **kw):
            raise subprocess.CalledProcessError(1, cmd, stderr=stderr)

        monkeypatch.setattr(man_mod.subprocess, "run", run)
        with pytest.raises(PackageError, match="would break the app") as caught:
            _install_python_deps(tmp_path)
        assert "its Python dependencies are not" in str(caught.value)

    def test_resolution_impossible_without_redirect_keeps_generic_error(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - demo-lib==2.0.0"
        )
        monkeypatch.setattr(man_mod, "is_launcher_install", lambda: False)
        monkeypatch.setattr(
            man_mod,
            "_probe_environment",
            lambda python: pytest.fail("non-launcher installs must not probe"),
        )
        stderr = (
            b"ERROR: Cannot install demo-lib==2.0.0 because these package versions "
            b"have conflicting dependencies.\n"
            b"The conflict is caused by:\n"
            b"    demo-lib 2.0.0 depends on demo-shipped>=2.0\n"
            b"ERROR: ResolutionImpossible: for help visit https://pip.pypa.io/\n"
        )

        def run(cmd, **kw):
            raise subprocess.CalledProcessError(1, cmd, stderr=stderr)

        monkeypatch.setattr(man_mod.subprocess, "run", run)
        with pytest.raises(PackageError) as caught:
            _install_python_deps(tmp_path)

        message = str(caught.value)
        assert (
            "The package files are installed but its Python dependencies are not"
            in message
        )
        assert "needs a different version of a library" not in message
        assert "ResolutionImpossible" in message

    def test_uv_fallback_gets_prefix_and_constraints(self, tmp_path, monkeypatch):
        calls = self._pipless(monkeypatch, tmp_path, uv="/bin/uv")
        payload = self._launcher_env(monkeypatch, tmp_path)
        _install_python_deps(tmp_path)
        uv_cmd = calls[-1]
        assert uv_cmd[:5] == ["/bin/uv", "pip", "install", "--python", "py"]
        assert uv_cmd[5:8] == ["--prefix", payload["prefix"], "-c"]
        assert uv_cmd[-1] == "x"

    @staticmethod
    def _pipless(monkeypatch, tmp_path, *, uv):
        (tmp_path / "kohaku.yaml").write_text("name: p\npython_dependencies:\n  - x")
        monkeypatch.setattr(man_mod, "python_command", lambda: ["py"])
        monkeypatch.setattr(man_mod.shutil, "which", lambda name: uv)
        calls = []
        has_pip = []

        def run(cmd, **kw):
            calls.append(cmd)
            if "ensurepip" in cmd:
                has_pip.append(True)
            elif cmd[:3] == ["py", "-m", "pip"] and not has_pip:
                raise subprocess.CalledProcessError(
                    1, cmd, stderr=b"No module named pip"
                )
            return subprocess.CompletedProcess(cmd, 0)

        monkeypatch.setattr(man_mod.subprocess, "run", run)
        return calls

    def test_redirected_install_makes_the_prefix_importable(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests"
        )
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "cfg"))
        prefix = launcher_paths.package_deps_prefix()
        deps_dirs = launcher_paths.scheme_site_dirs(prefix)
        self._launcher_env(
            monkeypatch,
            tmp_path,
            prefix=str(prefix),
            deps_dirs=[str(d) for d in deps_dirs],
            release_site=str(self._release_site(tmp_path / "release-site")),
        )
        release = str(Path(man_mod.__file__).parents[2])
        others = [entry for entry in sys.path if entry != release]
        monkeypatch.setattr(sys, "path", [release, "interpreter-site", *others])

        def run(cmd, **kw):
            for deps in deps_dirs:
                deps.mkdir(parents=True, exist_ok=True)
                (deps / "kt_new_package_dep.py").write_text(
                    "VALUE = 1\n", encoding="utf-8"
                )
            return subprocess.CompletedProcess(cmd, 0)

        monkeypatch.setattr(man_mod.subprocess, "run", run)
        _install_python_deps(tmp_path)

        # Same place a restart gives them: after the release, before the interpreter.
        expected = [release, *(str(d) for d in deps_dirs), "interpreter-site"]
        assert sys.path[: len(expected)] == expected
        assert importlib.util.find_spec("kt_new_package_dep") is not None

    def test_constraints_pin_every_release_distribution(self, tmp_path):
        blocker = tmp_path / "blocker"
        blocker.write_text("x", encoding="utf-8")
        release = self._release_site(
            tmp_path / "release-site",
            (("demo-shipped", "1.0.0"), ("Demo_Lib", "2.0.0")),
        )
        (release / "empty-9.9.9.dist-info").mkdir()
        (release / "empty-9.9.9.dist-info" / "METADATA").write_text(
            "Metadata-Version: 2.1\nVersion: 9.9.9\n", encoding="utf-8"
        )
        assert sorted(man_mod._release_constraints(release)) == [
            "Demo_Lib==2.0.0",
            "demo-shipped==1.0.0",
        ]

    def test_constraints_skip_a_nameless_distribution_under_the_backport(
        self, tmp_path
    ):
        # The importlib_metadata backport raises for a missing field where
        # the standard library returns None; importing it installs its finder.
        pytest.importorskip("importlib_metadata")
        release = self._release_site(
            tmp_path / "release-site", (("demo-shipped", "1.0.0"),)
        )
        (release / "empty-9.9.9.dist-info").mkdir()
        (release / "empty-9.9.9.dist-info" / "METADATA").write_text(
            "Metadata-Version: 2.1\nVersion: 9.9.9\n", encoding="utf-8"
        )
        (release / "blank-0.dist-info").mkdir()
        (release / "blank-0.dist-info" / "METADATA").write_text(
            "Metadata-Version: 2.1\nName: blank\n", encoding="utf-8"
        )
        assert man_mod._release_constraints(release) == ["demo-shipped==1.0.0"]

    def test_probe_child_inherits_release_before_package_deps(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\npython_dependencies:\n  - requests"
        )
        monkeypatch.setenv("PYTHONPATH", "boot")
        release = tmp_path / "release-site"
        sidecar.export_release_path(release)
        parts = man_mod.os.environ["PYTHONPATH"].split(man_mod.os.pathsep)
        deps = [
            str(d)
            for d in launcher_paths.scheme_site_dirs(
                launcher_paths.package_deps_prefix()
            )
        ]
        assert parts == [str(release), *deps, "boot"]

        self._launcher_env(monkeypatch, tmp_path)
        calls, _ = self._capture(monkeypatch)
        _install_python_deps(tmp_path)
        cmd, kw = calls[-1]
        assert "--prefix" in cmd and "-c" in cmd
        assert kw.get("env") is None
        assert man_mod.os.environ["PYTHONPATH"].split(man_mod.os.pathsep) == parts

    def test_environment_probe_reports_site_dirs_prefix_deps_and_release(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "cfg"))
        payload = man_mod._probe_environment([sys.executable])
        prefix = launcher_paths.package_deps_prefix()
        assert payload["prefix"] == str(prefix)
        assert payload["site_dirs"] == [
            str(d) for d in launcher_paths.scheme_site_dirs()
        ]
        assert payload["deps_dirs"] == [
            str(d) for d in launcher_paths.scheme_site_dirs(prefix)
        ]
        assert payload["release_site"]
        assert Path(payload["release_site"]).is_dir()

    def test_env_probe_script_matches_launcher_scheme_dirs(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "cfg"))
        prefix = tmp_path / "probe-prefix"
        result = subprocess.run(
            [sys.executable, "-c", man_mod._ENV_PROBE, str(prefix)],
            capture_output=True,
            text=True,
            check=True,
        )
        payload = json.loads(result.stdout)
        assert payload["deps_dirs"] == [
            str(d) for d in launcher_paths.scheme_site_dirs(prefix)
        ]
        assert payload["site_dirs"] == [
            str(d) for d in launcher_paths.scheme_site_dirs()
        ]


class TestGetPackageFrameworkHints:
    def test_none_root_returns_empty(self):
        assert get_package_framework_hints(None) == {}

    def test_no_hints_section_returns_empty(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text("name: p")
        assert get_package_framework_hints(tmp_path) == {}

    def test_framework_hints_block_read_and_stringified(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\nframework_hints:\n  tool_syntax: 'use ##'\n  count: 3\n  empty:"
        )
        hints = get_package_framework_hints(tmp_path)
        assert hints["tool_syntax"] == "use ##"
        # Non-string values coerced to str; None → "".
        assert hints["count"] == "3"
        assert hints["empty"] == ""

    def test_framework_hint_overrides_alias_accepted(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text(
            "name: p\nframework_hint_overrides:\n  k: v"
        )
        assert get_package_framework_hints(tmp_path) == {"k": "v"}

    def test_malformed_hints_section_returns_empty(self, tmp_path):
        # framework_hints is a list, not a dict → ignored.
        (tmp_path / "kohaku.yaml").write_text("name: p\nframework_hints:\n  - a\n  - b")
        assert get_package_framework_hints(tmp_path) == {}


class TestForceRmtree:
    def test_removes_tree_including_readonly_files(self, tmp_path):
        import os
        import stat

        root = tmp_path / "tree"
        sub = root / "sub"
        sub.mkdir(parents=True)
        ro_file = sub / "locked.txt"
        ro_file.write_text("data")
        # Make the file read-only — the onexc/onerror hook must clear it.
        os.chmod(ro_file, stat.S_IREAD)
        _force_rmtree(root)
        assert not root.exists()
