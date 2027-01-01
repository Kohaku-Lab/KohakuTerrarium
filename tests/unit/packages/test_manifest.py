"""The Python packages a KT package needs: which command installs them, and where to."""

import importlib.metadata
import importlib.util
import json
import os
import stat
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.words import in_all_languages
from kohakuterrarium.errors import LibraryVersionError, PackageError
from kohakuterrarium.launcher import paths as launcher_paths
from kohakuterrarium.packages.libraries import fitting
from kohakuterrarium.packages import manifest
from kohakuterrarium.packages.manifest import (
    _force_rmtree,
    _install_python_deps,
    _load_manifest,
    get_package_framework_hints,
    renew_libraries,
)
from kohakuterrarium.utils.process.interpreter import own_module
from tests.helpers.system.programs import answer_programs

PIP = [sys.executable, *own_module("pip", "install")]
CONFLICT = b"""ERROR: Cannot install demo-lib==2.0.0 because of conflicting dependencies.
The conflict is caused by:
    demo-lib 2.0.0 depends on demo-shipped>=2.0
    The user requested (constraint) demo-shipped==1.0.0
ERROR: ResolutionImpossible: for help visit https://pip.pypa.io/
"""


class _Programs:
    """The programs that are run; ``fail`` maps a word of a command to what it says."""

    def __init__(self):
        self.commands, self.constraints, self.fail = [], [], {}

    def run(self, command, **_):
        self.commands.append(command)
        asked = command[command.index("pip") :] if "pip" in command else []
        if "-c" in asked:
            pins = Path(asked[asked.index("-c") + 1]).read_text(encoding="utf-8")
            self.constraints.append(set(pins.split()))
        for word, stderr in self.fail.items():
            if word in command:
                raise subprocess.CalledProcessError(1, command, stderr=stderr)
        return subprocess.CompletedProcess(command, 0)


@pytest.fixture
def programs(monkeypatch):
    programs = _Programs()
    answer_programs(monkeypatch, manifest, programs.run)
    monkeypatch.setattr(manifest, "is_launcher_install", lambda: False)
    monkeypatch.setattr(manifest, "package_install", lambda: None)
    return programs


@pytest.fixture
def package(tmp_path):
    folder = tmp_path / "package"
    folder.mkdir()
    (folder / "kohaku.yaml").write_text("name: p\npython_dependencies: [rich, httpx]")
    return folder


def test_the_commands_of_one_package(programs, package):
    requirements = package / "requirements.txt"
    requirements.write_text("rich\n")
    _install_python_deps(package, deps="never")
    with pytest.raises(PackageError, match="deps policy"):
        _install_python_deps(package, deps="ask")
    assert programs.commands == []
    _install_python_deps(package)
    declared, listed = programs.commands
    assert declared == [*PIP, "rich", "httpx"]
    assert listed == [*PIP, "-r", str(requirements)]


def test_an_update_asks_for_newer_libraries_but_not_for_those_of_kt(programs, package):
    """``httpx`` is KT's own, and ``black`` would come from another index."""
    (package / "kohaku.yaml").write_text(
        "name: p\npython_dependencies: ['pytest>=1,<99', httpx]", "utf-8"
    )
    (package / "requirements.txt").write_text("--index-url https://x.test\nblack\n")
    assert renew_libraries(package) == []
    [command] = programs.commands
    assert command[: len(PIP) + 1] == [*PIP, "--upgrade"]
    assert [one for one in command[len(PIP) + 3 :]] == ["pytest<99,>=1"]
    assert any(one.startswith("httpx") for one in programs.constraints[0])


@pytest.mark.parametrize("uv", [None, "/bin/uv"])
def test_an_interpreter_without_pip(programs, package, monkeypatch, uv):
    monkeypatch.setattr(manifest, "python_command", lambda: ["py"])
    monkeypatch.setattr(manifest.shutil, "which", lambda name: uv)
    run = programs.run
    has_pip = []

    def without_pip(command, **options):
        done = run(command, **options)
        if "ensurepip" in command:
            has_pip.append(True)
        elif command[0] == "py" and "pip" in command and not has_pip:
            raise subprocess.CalledProcessError(
                1, command, stderr=b"No module named pip"
            )
        return done

    answer_programs(monkeypatch, manifest, without_pip)
    _install_python_deps(package)
    if uv:
        by_uv = [uv, "pip", "install", "--python", "py", "rich", "httpx"]
        assert programs.commands[1:] == [by_uv]
        return
    assert programs.commands[1:] == [
        ["py", *own_module("ensurepip", "--default-pip")],
        ["py", *own_module("pip", "install", "rich", "httpx")],
    ]
    has_pip.clear()
    programs.fail = {"ensurepip": b"nope"}
    with pytest.raises(PackageError, match="no pip"):
        _install_python_deps(package)


def test_another_failure_of_pip_is_told_and_not_tried_again(programs, package):
    programs.fail = {"pip": CONFLICT}
    with pytest.raises(PackageError, match="ResolutionImpossible") as failure:
        _install_python_deps(package)
    assert "its Python dependencies are not" in str(failure.value)
    assert "needs a different version" not in str(failure.value)
    assert len(programs.commands) == 1


def test_two_installs_wait_for_each_other(programs, package, monkeypatch):
    started, release = threading.Event(), threading.Event()
    running, most = [], []

    def slow(command, **_):
        running.append(command)
        most.append(len(running))
        started.set()
        release.wait(30)
        running.pop()
        return subprocess.CompletedProcess(command, 0)

    answer_programs(monkeypatch, manifest, slow)
    installs = [
        threading.Thread(target=_install_python_deps, args=(package,)) for _ in range(2)
    ]
    installs[0].start()
    assert started.wait(30)
    installs[1].start()
    installs[1].join(0.05)
    release.set()
    for install in installs:
        install.join(30)
    assert most == [1, 1]


class TestShippedRelease:
    """An app whose own libraries must not be written to."""

    @pytest.fixture
    def release(self, programs, monkeypatch, tmp_path):
        """What the interpreter of the app says of itself."""
        shipped = tmp_path / "release"
        for number, words in enumerate(
            ("Name: demo-shipped\nVersion: 1.0.0", "Name: Demo_Lib\nVersion: 2.0.0")
            + ("Version: 9.9.9",)
        ):
            info = shipped / f"d{number}-1.dist-info"
            info.mkdir(parents=True)
            text = f"Metadata-Version: 2.1\n{words}\n"
            (info / "METADATA").write_text(text, encoding="utf-8")
        (tmp_path / "file").write_text("no folder can be made below")
        prefix = tmp_path / "prefix"
        environment = {
            "site_dirs": [str(tmp_path / "file" / "site")],
            "prefix": str(prefix),
            "deps_dirs": [str(d) for d in launcher_paths.scheme_site_dirs(prefix)],
            "release_site": str(shipped),
        }
        monkeypatch.setattr(manifest, "is_launcher_install", lambda: True)
        monkeypatch.setattr(manifest, "_probe_environment", lambda python: environment)
        monkeypatch.setattr(sys, "path", list(sys.path))
        return environment

    def test_the_users_folder_is_used_and_shipped_versions_stay(
        self, programs, package, release
    ):
        (package / "requirements.txt").write_text("rich\n")
        _install_python_deps(package)
        declared, listed = programs.commands
        for command in (declared, listed):
            assert command[: len(PIP) + 3] == [
                *PIP,
                "--prefix",
                release["prefix"],
                "-c",
            ]
        assert declared[len(PIP) + 4 :] == ["rich", "httpx"]
        assert listed[len(PIP) + 4 :] == ["-r", str(package / "requirements.txt")]
        pins = {"demo-shipped==1.0.0", "Demo_Lib==2.0.0"}
        assert programs.constraints == [pins, pins]

    def test_an_interpreter_the_user_may_write_to_is_used(
        self, programs, package, release, tmp_path
    ):
        missing = tmp_path / "missing" / "site-packages"
        release["site_dirs"] = [str(missing)]
        _install_python_deps(package)
        assert programs.commands == [[*PIP, "rich", "httpx"]]
        assert not missing.exists()

    @pytest.mark.parametrize(
        "broken, words",
        [
            ("deps_dirs", "not writable"),
            ("release_site", "could not locate the active"),
        ],
    )
    def test_nothing_is_run_where_it_cannot_end_well(
        self, programs, package, release, tmp_path, broken, words
    ):
        release[broken] = {
            "deps_dirs": [str(tmp_path / "file" / "deps")],
            "release_site": "",
        }[broken]
        with pytest.raises(PackageError, match=words):
            _install_python_deps(package)
        assert programs.commands == []

    @pytest.mark.parametrize(
        "stderr", [CONFLICT, b"No solution found when resolving: demo-shipped==1.0.0"]
    )
    def test_a_library_that_would_replace_a_shipped_one_is_named(
        self, programs, package, release, stderr
    ):
        programs.fail = {"pip": stderr}
        with pytest.raises(PackageError, match="would break the app") as failure:
            _install_python_deps(package)
        assert "demo-shipped==1.0.0" in str(failure.value)

    def test_what_was_installed_can_be_imported_at_once(
        self, programs, package, release, monkeypatch, tmp_path
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
        prefix = launcher_paths.package_deps_prefix()
        folders = launcher_paths.scheme_site_dirs(prefix)
        release.update(prefix=str(prefix), deps_dirs=[str(d) for d in folders])
        kt = str(Path(manifest.__file__).parents[2])
        others = [entry for entry in sys.path if entry != kt]
        monkeypatch.setattr(sys, "path", [kt, "interpreter", *others])
        run = programs.run

        def install(command, **options):
            for folder in folders:
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "kt_new_package_dep.py").write_text("VALUE = 1\n")
            return run(command, **options)

        answer_programs(monkeypatch, manifest, install)
        _install_python_deps(package)
        # after KT's own code, before the libraries of the interpreter
        assert sys.path[: len(folders) + 2] == [kt, *map(str, folders), "interpreter"]
        assert importlib.util.find_spec("kt_new_package_dep") is not None


def test_the_interpreter_names_the_folders_that_the_app_reads(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    prefix = launcher_paths.package_deps_prefix()
    found = manifest._probe_environment([sys.executable])
    assert Path(found.pop("release_site")).is_dir()
    assert found == {
        "prefix": str(prefix),
        "site_dirs": [str(d) for d in launcher_paths.scheme_site_dirs()],
        "deps_dirs": [str(d) for d in launcher_paths.scheme_site_dirs(prefix)],
    }


def test_a_manifest_with_the_other_ending_or_with_nothing_in_it(tmp_path):
    (tmp_path / "kohaku.yml").write_text("name: beta")
    assert _load_manifest(tmp_path) == {"name": "beta"}
    (tmp_path / "kohaku.yaml").write_text("")
    assert _load_manifest(tmp_path) == {}


@pytest.mark.parametrize(
    "block, hints",
    [
        (
            {"framework_hints": {"a": "x", "n": 3, "none": None}},
            {"a": "x", "n": "3", "none": ""},
        ),
        ({"framework_hint_overrides": {"k": "v"}}, {"k": "v"}),
        ({"framework_hints": ["a", "b"]}, {}),
        ({}, {}),
    ],
)
def test_the_texts_a_package_replaces(tmp_path, block, hints):
    (tmp_path / "kohaku.yaml").write_text(json.dumps(block))
    assert get_package_framework_hints(tmp_path) == hints


def test_a_folder_with_a_read_only_file_is_removed(tmp_path):
    (tmp_path / "tree" / "sub").mkdir(parents=True)
    locked = tmp_path / "tree" / "sub" / "locked.txt"
    locked.write_text("data")
    os.chmod(locked, stat.S_IREAD)
    _force_rmtree(tmp_path / "tree")
    assert not (tmp_path / "tree").exists()


def test_the_app_of_a_phone_takes_what_it_has_and_names_what_it_lacks(
    programs, package, monkeypatch
):
    monkeypatch.setenv("KT_PROFILE", "mobile")
    _install_python_deps(package)
    for wanted, has in (("no-such-library", "does not have it"), ("rich<1", "has ")):
        text = f"name: p\npython_dependencies: [httpx, '{wanted}']"
        (package / "kohaku.yaml").write_text(text)
        with pytest.raises(LibraryVersionError, match=f"p needs {wanted}") as told:
            _install_python_deps(package)
        assert has in str(told.value) and "httpx" not in str(told.value)
        assert len(in_all_languages(str(told.value))) == 5
    assert not programs.commands


@pytest.mark.parametrize(
    "wanted, refused, asked",
    [
        ("mcp>=2", "mcp<2,>=1.30.0", None),
        ("mcp<1.5", "mcp<2,>=1.30.0", None),
        ("mcp>1.30.0,<1.31", "", ["mcp<2,>=1.30.0"]),
        ("mcp~=1.90", "", ["mcp<2,>=1.30.0"]),
        ("mcp>=1.10", "", []),
        ("kt-other>=2", "", []),
    ],
)
def test_pip_changes_no_library_beyond_what_kt_works_with(
    programs, package, monkeypatch, wanted, refused, asked
):
    needs = ["mcp>=1.30.0,<2", "qrcode; extra == 'dev'"]
    monkeypatch.setattr(importlib.metadata, "requires", lambda _name: needs)
    here = {"mcp": "1.30.0", "kt-other": "1.0"}
    found = lambda name: SimpleNamespace(  # noqa: E731
        version=here[name], locate_file=lambda _: "elsewhere", requires=[]
    )
    monkeypatch.setattr(importlib.metadata, "distribution", found)
    text = f"name: p\npython_dependencies: ['{wanted}']"
    (package / "kohaku.yaml").write_text(text)
    if refused:
        with pytest.raises(LibraryVersionError) as told:
            _install_python_deps(package)
        assert refused in str(told.value) and wanted in str(told.value)
        assert len(in_all_languages(str(told.value))) == 5
        assert not programs.commands
        return
    _install_python_deps(package)
    assert programs.commands == [[*PIP, wanted, *asked]]


def test_what_a_release_ships_is_not_changed(programs, package, monkeypatch):
    monkeypatch.setattr(fitting, "brings_python", lambda: True)
    shipped = SimpleNamespace(
        version="1.30.0", locate_file=lambda _: Path(fitting.__file__).parents[3]
    )
    monkeypatch.setattr(importlib.metadata, "distribution", lambda _name: shipped)
    text = "name: p\npython_dependencies: ['mcp>=1.31']"
    (package / "kohaku.yaml").write_text(text)
    with pytest.raises(LibraryVersionError, match="mcp==1.30.0"):
        _install_python_deps(package)
    assert not programs.commands
