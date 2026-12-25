"""Interpreter mode: the embedded stub acting as a ``python`` command line.

Each case runs in a real child interpreter, as the stub does after it starts.
"""

import json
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


def _python(cwd, code, *args, stdin=None):
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code), *args],
        cwd=cwd,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.fixture
def release(cfg_home):
    """The site-packages of an active release with a module, and one beside it by ``.pth``."""
    site = paths.version_dir("9.9.9") / "site-packages"
    (site / "extra").mkdir(parents=True)
    (site / "kt_own.py").write_text("VALUE = 'release'\n", encoding="utf-8")
    (site / "extra" / "kt_beside.py").write_text("VALUE = 'release'\n")
    (site / "release.pth").write_text("extra\n", encoding="utf-8")
    write_active_pointer("9.9.9")
    return site


def test_the_mode_is_asked_for_by_its_flag_alone():
    assert interpreter_mode.requested(["stub", interpreter_mode.FLAG, "-c", "1"])
    assert not interpreter_mode.requested(["stub", "cli"])
    assert not interpreter_mode.requested(["stub"])


@pytest.mark.parametrize(
    ("args", "argv0"),
    [
        (["-u", "-X", "utf8", "-c", "import kt_tool"], "-c"),
        (["-m", "kt_tool"], None),
        (["kt_tool.py"], "kt_tool.py"),
        (["-"], "-"),
    ],
    ids=["code-after-switches", "module", "script", "stdin"],
)
def test_a_program_runs_with_its_own_arguments(tmp_path, args, argv0):
    (tmp_path / "kt_tool.py").write_text(
        "import json, os, sys\n"
        "print(json.dumps([*sys.argv, os.environ['KT_LAUNCHER_EXEC']]))\n"
    )
    result = _python(tmp_path, DRIVER, *args, "a", "b", stdin="import kt_tool\n")
    assert result.returncode == 0, result.stderr
    name, *rest = json.loads(result.stdout)
    assert rest == ["a", "b", "1"]
    assert argv0 is None or name == argv0


@pytest.mark.parametrize(
    ("args", "code", "told"),
    [
        (["-c", "raise SystemExit(7)"], 7, ""),
        (["-c", "raise SystemExit('boom')"], 1, "boom"),
        (["-c", "1/0"], 1, "ZeroDivisionError"),
        ([], 2, "usage"),
    ],
    ids=["status", "message", "exception", "no-program"],
)
def test_the_end_of_a_program_is_handed_on(tmp_path, args, code, told):
    result = _python(tmp_path, DRIVER, *args)
    assert result.returncode == code and told in result.stderr


def test_installed_packages_are_importable_but_the_release_wins(tmp_path, release):
    deps = paths.scheme_site_dirs(paths.package_deps_prefix())[0]
    (deps / "extra").mkdir(parents=True)
    for name in ("kt_own", "kt_beside", "kt_package"):
        (deps / f"{name}.py").write_text("VALUE = 'package'\n", encoding="utf-8")
    (deps / "extra" / "kt_package_beside.py").write_text("VALUE = 'package'\n")
    (deps / "package.pth").write_text("extra\n", encoding="utf-8")

    program = """
import json, kt_own, kt_beside, kt_package, kt_package_beside
modules = (kt_own, kt_beside, kt_package, kt_package_beside)
print(json.dumps([module.VALUE for module in modules]))
"""
    result = _python(tmp_path, DRIVER, "-c", program)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == ["release", "release", "package", "package"]


@pytest.mark.parametrize("release_exported", [True, False])
def test_an_older_launcher_hands_the_packages_on_to_child_processes(
    tmp_path, release, release_exported
):
    deps = [str(d) for d in paths.scheme_site_dirs(paths.package_deps_prefix())]
    inherited = [str(release), "boot"] if release_exported else ["boot"]
    result = _python(
        tmp_path,
        f"""
        import json, os
        from kohakuterrarium.launcher import interpreter_mode
        os.environ["PYTHONPATH"] = os.pathsep.join({inherited!r})
        for _ in range(2):
            interpreter_mode.activate_release({str(release)!r})
        print(json.dumps(os.environ["PYTHONPATH"].split(os.pathsep)))
        """,
    )
    assert result.returncode == 0, result.stderr
    of_release = [str(release), str(release / "extra")]
    expected = [*of_release, *deps, "boot"] if release_exported else ["boot"]
    assert json.loads(result.stdout) == expected


def test_activating_a_release_forgets_the_framework_but_not_the_launcher(tmp_path):
    """An older release has fewer modules; what looks for the ones of this KT ends it."""
    site = str(tmp_path / "site")
    older = tmp_path / "site" / "kohakuterrarium"
    (older / "only_files").mkdir(parents=True)
    (older / "__init__.py").touch()
    result = _python(
        tmp_path,
        f"""
        import json, sys
        from kohakuterrarium.launcher import interpreter_mode, paths
        import kohakuterrarium.errors
        interpreter_mode.activate_release({site!r})
        forgotten = "kohakuterrarium.errors" not in sys.modules
        import kohakuterrarium.only_files
        try:
            import kohakuterrarium.not_there_yet
        except ModuleNotFoundError as e:
            missing = e.name
        print(json.dumps([
            forgotten,
            missing,
            sys.modules.get("kohakuterrarium.launcher.paths") is paths,
            sys.path[0],
        ]))
        """,
    )
    assert result.returncode == 0, result.stderr
    missing = "kohakuterrarium.not_there_yet"
    assert json.loads(result.stdout) == [True, missing, True, site]
