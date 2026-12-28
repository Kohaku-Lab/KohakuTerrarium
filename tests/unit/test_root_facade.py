"""What ``import kohakuterrarium`` loads, and what it does inside an older app shell."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import kohakuterrarium as kt
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.launcher.paths import package_deps_prefix, scheme_site_dirs
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.terrarium.engine.engine import Terrarium

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"


def _fresh_python(code: str, extra_env: dict | None = None) -> dict:
    env = os.environ.copy()
    env.pop("KT_BUNDLED_RELEASE_DIR", None)
    env["PYTHONPATH"] = str(SRC)
    env.update(extra_env or {})
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_root_import_defers_public_implementation_modules():
    loaded = _fresh_python(
        "import json, sys; import kohakuterrarium; "
        "print(json.dumps(sorted(name for name in sys.modules "
        "if name.startswith('kohakuterrarium'))))"
    )

    assert "kohakuterrarium.studio" not in loaded
    assert "kohakuterrarium.terrarium" not in loaded
    assert "kohakuterrarium.core.agent" not in loaded
    assert "kohakuterrarium.core.conversation.context_snapshot" not in loaded
    assert "kohakuterrarium.validate" not in loaded
    assert "kohakuterrarium.session.store" not in loaded
    assert "kohakuterrarium.launcher" not in loaded


def test_public_terrarium_access_registers_group_hooks():
    state = _fresh_python(
        "import json; from kohakuterrarium import Terrarium; "
        "from kohakuterrarium.terrarium.tools import hooks as group_hooks; "
        "print(json.dumps([group_hooks._store_attach is not None, "
        "group_hooks._spawnable is not None, "
        "group_hooks._workspace_resolver is not None]))"
    )

    assert state == [True, True, True]


def test_root_names_are_the_real_objects():
    named = {
        "Agent": Agent,
        "ContextSnapshot": ContextSnapshot,
        "SessionStore": SessionStore,
        "Studio": Studio,
        "Terrarium": Terrarium,
    }
    assert {name: getattr(kt, name) for name in named} == named
    assert set(named) <= set(dir(kt)) & set(kt.__all__)
    with pytest.raises(AttributeError, match="no attribute 'missing'"):
        kt.missing


OLD_SHELL_PATHS = """
from pathlib import Path

BUNDLE = {bundle!r}


def bundled_release_dir():
    return None if BUNDLE is None else Path(BUNDLE)
"""

LEGACY_HANDOFF = """
for name in list(sys.modules):
    if name == "kohakuterrarium" or (
        name.startswith("kohakuterrarium.")
        and not name.startswith("kohakuterrarium.launcher")
    ):
        del sys.modules[name]
"""

ADOPTION_REPORT = """
import kohakuterrarium.utils.process.interpreter as interpreter
import kohakuterrarium.launcher as launcher
from kohakuterrarium.launcher.paths import bundled_release_dir, terminal_dir
release_bundle = bundled_release_dir()
report = {
    "launcher_path": [os.path.realpath(p) for p in launcher.__path__],
    "stub_flag": interpreter.STUB_FLAG,
    "terminal_dir": callable(terminal_dir),
    "env": os.environ.get("KT_BUNDLED_RELEASE_DIR"),
    "release_bundle": None if release_bundle is None else str(release_bundle),
}
"""


def _bundle(root: Path) -> Path:
    bundle = root / "bundled-release"
    bundle.mkdir(parents=True)
    (bundle / "kohakuterrarium-2.2.0-win-x64-py3.13.tar.gz").write_bytes(b"")
    return bundle


def _old_shell(root: Path, bundle: Path | None) -> Path:
    """A 2.2.0-style shell tree whose launcher predates the release's."""
    launcher = root / "shell" / "kohakuterrarium" / "launcher"
    launcher.mkdir(parents=True)
    (launcher.parent / "__init__.py").write_text("", encoding="utf-8")
    (launcher / "__init__.py").write_text("", encoding="utf-8")
    text = OLD_SHELL_PATHS.format(bundle=None if bundle is None else str(bundle))
    (launcher / "paths.py").write_text(text, encoding="utf-8")
    return root / "shell"


def _handoff(shell: Path, shell_import: str, extra_env: dict | None = None) -> dict:
    script = "\n".join(
        [
            "import json, os, sys",
            f"sys.path.insert(0, {str(shell)!r})",
            f"import {shell_import}",
            f"sys.path.insert(0, {str(SRC)!r})",
            LEGACY_HANDOFF,
            ADOPTION_REPORT,
            "print(json.dumps(report))",
        ]
    )
    return _fresh_python(script, extra_env)


def _release_launcher() -> list[str]:
    return [os.path.realpath(SRC / "kohakuterrarium" / "launcher")]


@pytest.mark.parametrize(
    "bundled, exported, shell_import",
    [
        (True, False, "kohakuterrarium.launcher.paths"),
        (True, True, "kohakuterrarium.launcher.paths"),
        (False, False, "kohakuterrarium.launcher.paths"),
        (False, False, "kohakuterrarium.launcher"),
    ],
    ids=["its bundle", "exported bundle first", "no bundle", "paths never loaded"],
)
def test_release_adopts_its_own_launcher_after_older_shell_handoff(
    tmp_path, bundled, exported, shell_import
):
    bundle = _bundle(tmp_path / "install") if bundled else None
    shell, env = _old_shell(tmp_path, bundle), {}
    if exported:
        bundle = _bundle(tmp_path / "exported")
        env["KT_BUNDLED_RELEASE_DIR"] = str(bundle)
    report = _handoff(shell, shell_import, env)
    found = report.pop("release_bundle")
    assert report == {
        "launcher_path": _release_launcher(),
        "stub_flag": "--kt-python",
        "terminal_dir": True,
        "env": None if bundle is None else str(bundle),
    }
    if bundle is not None:
        assert found == str(bundle)


def test_current_shell_activate_release_adopts_release_launcher(tmp_path):
    shell = tmp_path / "install" / "app"
    shutil.copytree(
        SRC / "kohakuterrarium" / "launcher",
        shell / "kohakuterrarium" / "launcher",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (shell / "kohakuterrarium" / "__init__.py").write_text("", encoding="utf-8")
    bundle = _bundle(shell)
    script = "\n".join(
        [
            "import json, os, sys",
            f"sys.path.insert(0, {str(shell)!r})",
            "from kohakuterrarium.launcher import interpreter_mode, log",
            "assert interpreter_mode.__file__.startswith(sys.path[0])",
            "shell_logger = log.get_logger()",
            "before = list(shell_logger.handlers)",
            f"interpreter_mode.activate_release({str(SRC)!r})",
            ADOPTION_REPORT,
            "import kohakuterrarium.launcher.log as release_log",
            "release_logger = release_log.get_logger()",
            "report['release_log'] = os.path.realpath(release_log.__file__)",
            "report['same_logger'] = release_logger is shell_logger",
            "report['same_handlers'] = release_logger.handlers == before",
            "report['handler_count'] = len(before)",
            "print(json.dumps(report))",
        ]
    )

    report = _fresh_python(script, {"KT_CONFIG_DIR": str(tmp_path / "config")})

    assert report["launcher_path"] == _release_launcher()
    assert report["env"] == str(bundle)
    assert report["release_bundle"] == str(bundle)
    assert report["release_log"].startswith(_release_launcher()[0])
    assert report["same_logger"] is True
    assert report["same_handlers"] is True
    assert report["handler_count"] == 2


OLD_SHELL_RELEASE_RUN = """
import importlib.util, json, os, subprocess, sys
sys.path.insert(0, {shell!r})
import kohakuterrarium.launcher.paths
sys.path.insert(0, {release!r})
exported = [{release!r}, {shell!r}]
if {reads_pth}:
    sys.path.insert(1, {beside!r})
if {exports_pth}:
    exported.insert(1, {beside!r})
os.environ["PYTHONPATH"] = os.pathsep.join(exported)
{handoff}
import kohakuterrarium
import yaml
def in_a_child(name):
    probe = "import " + name + " as found; print(found.VALUE)"
    command = [sys.executable, "-c", probe]
    return subprocess.run(command, capture_output=True, text=True).stdout.strip()
found = importlib.util.find_spec("kt_old_shell_dep")
print(json.dumps({{
    "here": found is not None,
    "pth": importlib.util.find_spec("kt_old_shell_pth_dep") is not None,
    "child": in_a_child("kt_old_shell_dep"),
    "beside": in_a_child("kt_release_beside"),
    "yaml": yaml.__file__,
    "path": sys.path,
    "exported": os.environ["PYTHONPATH"].split(os.pathsep),
}}))
"""


@pytest.mark.parametrize(
    ("installed", "reads_pth", "exports_pth"),
    [(True, False, False), (False, False, False), (True, True, False), (True,) * 3],
    ids=["shell-2.2.5", "no-packages-yet", "shell-2.2.7", "shell-of-today"],
)
def test_a_release_brings_its_libraries_whatever_shell_starts_it(
    tmp_path, monkeypatch, installed, reads_pth, exports_pth
):
    """Child processes too: they read no ``.pth`` file, and pywin32 needs its own."""
    config = tmp_path / "config"
    monkeypatch.setenv("KT_CONFIG_DIR", str(config))
    deps_dirs = scheme_site_dirs(package_deps_prefix())
    if installed:
        deps = deps_dirs[0]
        (deps / "extra").mkdir(parents=True)
        (deps / "kt_old_shell_dep.py").write_text("VALUE = 'deps'\n", encoding="utf-8")
        (deps / "extra.pth").write_text("extra\n", encoding="utf-8")
        (deps / "extra" / "kt_old_shell_pth_dep.py").write_text("", encoding="utf-8")
    # A release directory of its own, so its libraries differ from the interpreter's.
    release = tmp_path / "versions" / "9.9.9" / "site-packages"
    shutil.copytree(
        SRC / "kohakuterrarium" / "launcher",
        release / "kohakuterrarium" / "launcher",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy2(SRC / "kohakuterrarium" / "__init__.py", release / "kohakuterrarium")
    (release / "yaml.py").write_text("", encoding="utf-8")
    beside = release / "beside"
    beside.mkdir()
    (release / "release.pth").write_text("beside\n", encoding="utf-8")
    (beside / "kt_release_beside.py").write_text("VALUE = 'release'\n")
    for deps in deps_dirs if installed else ():
        (deps / "yaml.py").write_text("", encoding="utf-8")
    shell = _old_shell(tmp_path, None)

    report = _fresh_python(
        OLD_SHELL_RELEASE_RUN.format(
            shell=str(shell),
            release=str(release),
            beside=str(beside),
            reads_pth=reads_pth,
            exports_pth=exports_pth,
            handoff=LEGACY_HANDOFF,
        ),
        {"KT_CONFIG_DIR": str(config)},
    )

    assert report["here"] is installed
    assert report["pth"] is installed
    assert report["child"] == ("deps" if installed else "")
    assert report["beside"] == "release"
    assert Path(report["yaml"]).parent == release
    deps_paths = [str(deps) for deps in deps_dirs]
    of_release = [str(release), str(beside)]
    assert report["exported"] == [*of_release, *deps_paths, str(shell)]
    assert report["path"].count(str(beside)) == 1
    if installed:
        order = [report["path"].index(p) for p in (*of_release, *deps_paths)]
        assert order == sorted(order)
        assert order[-1] < report["path"].index(str(shell))
    else:
        assert not set(deps_paths) & set(report["path"])


def test_same_tree_launcher_keeps_its_module_identity():
    script = "\n".join(
        [
            "import json, os, sys",
            "import kohakuterrarium.launcher.paths as before",
            LEGACY_HANDOFF,
            f"sys.path.insert(0, os.path.join({str(SRC)!r}, '..', 'src'))",
            "import kohakuterrarium",
            "print(json.dumps({",
            "    'same': sys.modules['kohakuterrarium.launcher.paths'] is before,",
            "    'reimported_from': kohakuterrarium.__file__,",
            "    'env': os.environ.get('KT_BUNDLED_RELEASE_DIR'),",
            "}))",
        ]
    )

    report = _fresh_python(script)

    assert ".." in report["reimported_from"]
    assert report["same"] is True
    assert report["env"] is None
