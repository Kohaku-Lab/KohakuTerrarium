"""The one-line installers, run against an archive made here and served from disk."""

import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
INSTALL_SH = ROOT / "packaging" / "terminal" / "install.sh"
INSTALL_PS1 = ROOT / "packaging" / "terminal" / "install.ps1"

FAKE_PYTHON = """#!/bin/sh
case "$*" in
    *"import kohakuterrarium.launcher"*) exit ${KT_TEST_BROKEN:-0} ;;
esac
echo "$*" >> "$HOME/launcher.log"
case "$*" in
    *"shims install"*) echo "wrote kt"; echo; echo "advice"; exit ${KT_TEST_NO_SHIMS:-0} ;;
esac
"""


@pytest.mark.skipif(sys.platform == "win32", reason="the installer of Linux and macOS")
class TestInstallSh:
    @pytest.fixture
    def machine(self, tmp_path):
        """A home, a release folder and commands that describe the machine."""
        home = tmp_path / "home"
        release = tmp_path / "release"
        commands = tmp_path / "commands"
        for folder in (home, release, commands):
            folder.mkdir()

        def command(name, body):
            path = commands / name
            path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
            path.chmod(0o755)

        def publish(content):
            archive = release / "kt-runtime-linux-x64.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                for name, text in {
                    "python/bin/python3": FAKE_PYTHON,
                    "bootstrap/marker": content,
                }.items():
                    info = tarfile.TarInfo(f"kt-runtime/{name}")
                    info.mode = 0o755
                    info.size = len(text.encode())
                    tar.addfile(info, io.BytesIO(text.encode()))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            Path(f"{archive}.sha256").write_text(
                f"{digest}  {archive.name}\n", encoding="utf-8"
            )
            return digest

        def run(**env):
            return subprocess.run(
                ["sh", str(INSTALL_SH), "--base", release.as_uri()],
                env={
                    "PATH": f"{commands}:{os.environ['PATH']}",
                    "HOME": str(home),
                    "SHELL": "/bin/bash",
                    **env,
                },
                capture_output=True,
                text=True,
            )

        command("uname", 'case "$1" in -s) echo Linux ;; -m) echo x86_64 ;; esac')
        command("getconf", 'echo "glibc 2.39"')
        publish("one")
        run.home, run.command, run.publish = home, command, publish
        return run

    def test_a_second_run_downloads_only_a_new_runtime(self, machine):
        terminal = machine.home / ".kohakuterrarium" / "runtime" / "terminal"
        first = machine()
        assert first.returncode == 0, first.stderr
        assert "Downloading" in first.stdout
        assert "--install --channel stable" in (
            machine.home / "launcher.log"
        ).read_text(encoding="utf-8")

        (terminal / "bootstrap" / "marker").write_text("refreshed by self-update")
        again = machine()
        assert again.returncode == 0, again.stderr
        assert "Downloading" not in again.stdout
        assert "already in place" in again.stdout
        assert (terminal / "bootstrap" / "marker").read_text().startswith("refreshed")

        repaired = machine(KT_TEST_BROKEN="1")
        assert "Downloading" in repaired.stdout
        assert (terminal / "bootstrap" / "marker").read_text() == "one"

        digest = machine.publish("two")
        assert "Downloading" in machine().stdout
        assert (terminal / "bootstrap" / "marker").read_text() == "two"
        assert (terminal / "archive.sha256").read_text().strip() == digest
        assert sorted(p.name for p in terminal.parent.iterdir()) == ["terminal"]

    @pytest.mark.parametrize(
        ("shell", "line"),
        [
            ("/bin/bash", ">> ~/.bashrc"),
            ("/usr/bin/zsh", ">> ~/.zshrc"),
            ("/usr/bin/fish", "fish_add_path ~/.local/bin"),
            ("/bin/dash", ">> ~/.profile"),
        ],
    )
    def test_the_last_lines_start_it_without_a_path_entry(self, machine, shell, line):
        out = machine(SHELL=shell).stdout
        assert f"    {machine.home}/.local/bin/kt-ui\n" in out
        assert out.rstrip().endswith(line)
        assert "wrote kt\n" in out and "advice" not in out
        if "fish" not in shell:
            assert """echo 'export PATH="$HOME/.local/bin:$PATH"'""" in out

    def test_the_last_line_is_short_when_the_folder_is_on_path(self, machine):
        path = f"{machine.home}/../commands:{os.environ['PATH']}"
        out = machine(PATH=f"{path}:{machine.home}/.local/bin").stdout
        assert out.rstrip().endswith("Start with:  kt-ui")

    @pytest.mark.parametrize(
        ("getconf", "ldd", "said"),
        [
            ("echo glibc 2.27", "exit 1", "glibc 2.27"),
            ("exit 1", "echo 'musl libc (x86_64)' >&2; exit 1", "musl"),
        ],
    )
    def test_a_system_the_builds_do_not_run_on_is_refused_first(
        self, machine, getconf, ldd, said
    ):
        machine.command("getconf", getconf)
        machine.command("ldd", ldd)
        result = machine()
        assert result.returncode == 1
        assert said in result.stderr and "pip install --user" in result.stderr
        assert "Downloading" not in result.stdout
        assert not (machine.home / ".kohakuterrarium").exists()

    @pytest.mark.parametrize(
        ("getconf", "ldd"),
        [
            ("echo glibc 2.28", "exit 1"),
            ("echo glibc 2.31.9000", "exit 1"),
            ("echo glibc 3.0", "exit 1"),
            ("exit 1", "exit 1"),
        ],
    )
    def test_a_newer_or_unknown_system_goes_on(self, machine, getconf, ldd):
        machine.command("getconf", getconf)
        machine.command("ldd", ldd)
        result = machine()
        assert result.returncode == 0, result.stderr

    def test_missing_commands_are_a_failure(self, machine):
        result = machine(KT_TEST_NO_SHIMS="1")
        assert result.returncode == 1
        assert "were not created" in result.stderr and "advice" in result.stdout

    def test_a_damaged_download_leaves_the_runtime_in_place(self, machine):
        assert machine().returncode == 0
        machine.publish("two")
        archive = machine.home.parent / "release" / "kt-runtime-linux-x64.tar.gz"
        archive.write_bytes(archive.read_bytes() + b"x")
        result = machine()
        assert result.returncode == 1 and "checksum mismatch" in result.stderr
        runtime = machine.home / ".kohakuterrarium" / "runtime"
        assert (runtime / "terminal/bootstrap/marker").read_text() == "one"
        assert sorted(p.name for p in runtime.iterdir()) == ["terminal"]


@pytest.mark.skipif(sys.platform != "win32", reason="the installer of Windows")
class TestInstallPs1:
    def _run(self, tmp_path, body, **env):
        source = INSTALL_PS1.read_text(encoding="utf-8")
        functions, call = source.rstrip().rsplit("\n", 1)
        assert call == "Install-KohakuTerrarium"
        script = tmp_path / "run.ps1"
        script.write_text(
            f'$ErrorActionPreference = "Stop"\n{functions}\n$KtRecord = "archive.sha256"\n{body}\n',
            encoding="utf-8",
        )
        shell = shutil.which("powershell") or shutil.which("pwsh")
        return subprocess.run(
            [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            env={**os.environ, **env},
            capture_output=True,
            text=True,
            errors="replace",
        )

    @pytest.mark.parametrize("with_tar", [True, False], ids=["tar", "zipfile"])
    def test_the_archive_is_unpacked_with_and_without_tar(self, tmp_path, with_tar):
        archive = tmp_path / "runtime.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("kt-runtime/python/python.exe", "x")
            zf.writestr("kt-runtime/bootstrap/a b/c.py", "y")
        out = tmp_path / "out"
        out.mkdir()
        # The function looks for tar under $env:SystemRoot.
        root = "" if with_tar else f'$env:SystemRoot = "{tmp_path}"\n'
        result = self._run(tmp_path, f'{root}Expand-KtArchive "{archive}" "{out}"')
        assert result.returncode == 0, result.stderr
        assert (out / "kt-runtime/python/python.exe").read_text() == "x"
        assert (out / "kt-runtime/bootstrap/a b/c.py").read_text() == "y"

    def test_a_runtime_that_does_not_start_or_match_is_not_kept(self, tmp_path):
        (tmp_path / "python").mkdir()
        (tmp_path / "python" / "python.exe").write_bytes(b"not a program")
        (tmp_path / "archive.sha256").write_text("abc\n", encoding="utf-8")
        body = "\n".join(
            f'Test-KtRuntime "{tmp_path}" "{digest}"' for digest in ("abc", "def")
        )
        result = self._run(tmp_path, body)
        assert result.stdout.split() == ["False", "False"], result.stderr


def test_both_installers_record_the_checksum_in_the_same_file():
    names = [
        re.search(pattern, path.read_text(encoding="utf-8"), re.M)[1]
        for pattern, path in (
            (r"^RECORD=(\S+)", INSTALL_SH),
            (r'\$KtRecord = "([^"]+)"', INSTALL_PS1),
        )
    ]
    assert names == ["archive.sha256"] * 2
