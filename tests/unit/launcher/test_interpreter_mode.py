"""Interpreter mode: the embedded stub acting as a ``python`` command line.

Each case runs ``interpreter_mode.run`` in a real child interpreter, exactly as
the stub does after it starts, and checks what that child produced.
"""

import json
import os
import subprocess
import sys
import textwrap

import pytest

from kohakuterrarium.launcher import interpreter_mode, paths
from kohakuterrarium.launcher.tree_ops import write_active_pointer

DRIVER = textwrap.dedent("""
    import sys
    from kohakuterrarium.launcher import interpreter_mode
    sys.exit(interpreter_mode.run(["stub", interpreter_mode.FLAG, *sys.argv[1:]]))
    """)


def _run(args, *, cwd, env=None, stdin=None):
    return subprocess.run(
        [sys.executable, "-c", DRIVER, *args],
        cwd=cwd,
        env={**os.environ, **(env or {})},
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.fixture
def release_home(tmp_path):
    """A config dir whose active release tree provides a marker module."""
    home = tmp_path / "home"
    site = home / "runtime" / "versions" / "9.9.9" / "site-packages"
    site.mkdir(parents=True)
    (site / "ktmarker.py").write_text("VALUE = 'from-release-tree'\n", encoding="utf-8")
    extra = site / "extra-dependencies"
    extra.mkdir()
    (extra / "ktmarker_extra.py").write_text("VALUE = 'from-pth'\n", encoding="utf-8")
    (site / "dependencies.pth").write_text("extra-dependencies\n", encoding="utf-8")
    os.environ["KT_CONFIG_DIR"] = str(home)
    try:
        write_active_pointer("9.9.9")
    finally:
        del os.environ["KT_CONFIG_DIR"]
    return home


def test_requested_only_for_the_flag():
    assert interpreter_mode.requested(["stub", interpreter_mode.FLAG, "-c", "1"])
    assert not interpreter_mode.requested(["stub", "cli"])
    assert not interpreter_mode.requested(["stub"])


def test_dash_c_runs_code_with_argv_and_returns_zero(tmp_path):
    result = _run(["-c", "import sys; print(sys.argv)", "a", "b"], cwd=tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "['-c', 'a', 'b']"


def test_exit_status_and_stderr_are_propagated(tmp_path):
    code = _run(["-c", "raise SystemExit(7)"], cwd=tmp_path)
    assert code.returncode == 7
    text = _run(["-c", "raise SystemExit('boom')"], cwd=tmp_path)
    assert text.returncode == 1 and "boom" in text.stderr
    failing = _run(["-c", "1/0"], cwd=tmp_path)
    assert failing.returncode == 1 and "ZeroDivisionError" in failing.stderr


def test_switches_before_the_program_are_skipped(tmp_path):
    result = _run(["-u", "-X", "utf8", "-c", "print('ok')"], cwd=tmp_path)
    assert result.stdout.strip() == "ok"


def test_module_mode_runs_a_module_as_main(tmp_path):
    (tmp_path / "ktrunme.py").write_text(
        "import sys\nprint(__name__, sys.argv[1:])\n", encoding="utf-8"
    )
    result = _run(["-m", "ktrunme", "x"], cwd=tmp_path)
    assert result.stdout.strip() == "__main__ ['x']"


def test_script_mode_runs_a_file_with_its_own_argv(tmp_path):
    script = tmp_path / "tool.py"
    script.write_text(
        "import json, sys\nprint(json.dumps(sys.argv))\n", encoding="utf-8"
    )
    result = _run([str(script), "q"], cwd=tmp_path)
    assert json.loads(result.stdout) == [str(script), "q"]


def test_stdin_program_is_executed(tmp_path):
    result = _run(["-"], cwd=tmp_path, stdin="print('from stdin')\n")
    assert result.stdout.strip() == "from stdin"


def test_missing_program_prints_usage(tmp_path):
    result = _run([], cwd=tmp_path)
    assert result.returncode == 2 and "usage" in result.stderr


def test_active_release_tree_is_importable(tmp_path, release_home):
    result = _run(
        ["-c", "import ktmarker; print(ktmarker.VALUE)"],
        cwd=tmp_path,
        env={"KT_CONFIG_DIR": str(release_home)},
    )
    assert result.stdout.strip() == "from-release-tree"


def test_active_release_resolves_pth_dependencies(tmp_path, release_home):
    result = _run(
        ["-c", "import ktmarker_extra; print(ktmarker_extra.VALUE)"],
        cwd=tmp_path,
        env={"KT_CONFIG_DIR": str(release_home)},
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "from-pth"


def test_active_release_activates_private_package_deps(
    tmp_path, release_home, monkeypatch
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(release_home))
    deps = paths.scheme_site_dirs(paths.package_deps_prefix())[0]
    deps.mkdir(parents=True)
    (deps / "ktpkgdep.py").write_text("VALUE = 'from-package-deps'\n", encoding="utf-8")
    # Same module name as the release's .pth directory: the release copy must win.
    (deps / "ktmarker_extra.py").write_text("VALUE = 'from-deps'\n", encoding="utf-8")
    extra = deps / "deps-extra"
    extra.mkdir()
    (extra / "ktpkgdep_pth.py").write_text("VALUE = 'deps-pth'\n", encoding="utf-8")
    (deps / "deps.pth").write_text("deps-extra\n", encoding="utf-8")
    release_site = release_home / "runtime" / "versions" / "9.9.9" / "site-packages"
    script = (
        "import json, sys; import ktpkgdep, ktpkgdep_pth, ktmarker_extra; "
        "print(json.dumps({"
        "'value': ktpkgdep.VALUE, 'pth': ktpkgdep_pth.VALUE, "
        "'release_pth_vs_deps': ktmarker_extra.VALUE, "
        f"'release_index': sys.path.index({str(release_site)!r}), "
        f"'deps_index': sys.path.index({str(deps)!r})}}))"
    )
    result = _run(
        ["-c", script],
        cwd=tmp_path,
        env={"KT_CONFIG_DIR": str(release_home)},
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["value"] == "from-package-deps"
    assert data["pth"] == "deps-pth"
    assert data["release_pth_vs_deps"] == "from-pth"
    assert data["release_index"] < data["deps_index"]


def test_release_copy_wins_over_package_deps(tmp_path, release_home, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(release_home))
    deps = paths.scheme_site_dirs(paths.package_deps_prefix())[0]
    deps.mkdir(parents=True)
    (deps / "ktmarker.py").write_text("VALUE = 'from-package-deps'\n", encoding="utf-8")
    result = _run(
        ["-c", "import ktmarker; print(ktmarker.VALUE)"],
        cwd=tmp_path,
        env={"KT_CONFIG_DIR": str(release_home)},
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "from-release-tree"


@pytest.mark.parametrize("release_exported", [True, False])
def test_package_deps_reach_child_processes_that_import_the_release(
    tmp_path, release_home, monkeypatch, release_exported
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(release_home))
    deps = [str(d) for d in paths.scheme_site_dirs(paths.package_deps_prefix())]
    release = str(release_home / "runtime" / "versions" / "9.9.9" / "site-packages")
    inherited = [release, "boot"] if release_exported else ["boot"]
    script = textwrap.dedent(f"""
        import json, os
        from kohakuterrarium.launcher import interpreter_mode
        os.environ["PYTHONPATH"] = os.pathsep.join({inherited!r})
        for _ in range(2):
            interpreter_mode.activate_release({release!r})
        print(json.dumps(os.environ["PYTHONPATH"].split(os.pathsep)))
        """)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    of_release = [release, os.path.join(release, "extra-dependencies")]
    expected = [*of_release, *deps, "boot"] if release_exported else ["boot"]
    assert json.loads(result.stdout) == expected


def test_without_a_pointer_nothing_is_added(tmp_path):
    home = tmp_path / "empty"
    home.mkdir()
    result = _run(
        [
            "-c",
            "import json, sys; print(json.dumps(any('9.9.9' in p for p in sys.path)))",
        ],
        cwd=tmp_path,
        env={"KT_CONFIG_DIR": str(home)},
    )
    assert json.loads(result.stdout) is False


def test_launcher_marker_is_set_for_the_program(tmp_path):
    result = _run(
        ["-c", "import os; print(os.environ.get('KT_LAUNCHER_EXEC'))"], cwd=tmp_path
    )
    assert result.stdout.strip() == "1"


def test_activate_release_keeps_launcher_modules_and_drops_the_rest(tmp_path):
    """Runs in a child: evicting modules would break class identity in this process."""
    site = str(tmp_path / "site")
    script = textwrap.dedent(f"""
        import json, sys
        from kohakuterrarium.launcher import interpreter_mode, paths
        import kohakuterrarium.errors
        interpreter_mode.activate_release({site!r})
        print(json.dumps({{
            "errors_dropped": "kohakuterrarium.errors" not in sys.modules,
            "launcher_kept": sys.modules.get("kohakuterrarium.launcher.paths") is paths,
            "site_first": sys.path[0],
        }}))
        """)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert json.loads(result.stdout) == {
        "errors_dropped": True,
        "launcher_kept": True,
        "site_first": site,
    }
