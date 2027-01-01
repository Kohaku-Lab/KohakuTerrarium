"""The one-line installers, run against an archive made here and served from disk."""

import contextlib
import hashlib
import io
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import zipfile
from pathlib import Path

import pytest

from kohakuterrarium.cli.install.shell_path import PATH_MARK, remove_from_path

if sys.platform != "win32":
    import pty

ROOT = Path(__file__).resolve().parents[3]
INSTALL_SH = ROOT / "packaging" / "terminal" / "install.sh"
INSTALL_PS1 = ROOT / "packaging" / "terminal" / "install.ps1"

# Only what the installer says comes from the launcher itself.
FAKE_PYTHON = f"""#!/bin/sh
case "$*" in
    *launcher.trouble.installer*) PYTHONPATH="{ROOT / "src"}" exec "${{KT_TEST_OLD:-{sys.executable}}}" "$@" ;;
    *"import kohakuterrarium.launcher"*) exit ${{KT_TEST_BROKEN:-0}} ;;
esac
echo "$*" >> "$HOME/launcher.log"
case "$*" in
    *"shims install"*) echo "wrote kt"; echo; echo "advice"; exit ${{KT_TEST_NO_SHIMS:-0}} ;;
    *"shims check"*) echo "older one first" >&2; exit ${{KT_TEST_CHECK:-0}} ;;
esac
"""


DOWNLOADING = "kt-runtime-linux-x64.tar.gz ("


def write_member(archive: Path, name: str) -> None:
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo(name)
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))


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

        def publish(content, system="linux-x64"):
            archive = release / f"kt-runtime-{system}.tar.gz"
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

        def environment(env):
            return {
                "PATH": f"{commands}:{env.pop('ON_PATH', commands)}:{os.environ['PATH']}",
                "HOME": str(home),
                "SHELL": "/bin/bash",
                "LC_ALL": "C",
                **env,
            }

        def run(**env):
            return subprocess.run(
                ["sh", str(INSTALL_SH), "--base", env.pop("BASE", release.as_uri())],
                env=environment(env),
                capture_output=True,
                text=True,
                start_new_session=True,
            )

        def in_terminal(typed, **env):
            """Pipe the script to ``sh`` in a terminal, as ``curl | sh`` does."""
            pid, terminal = pty.fork()
            if pid == 0:
                script = f"cat {INSTALL_SH} | sh -s -- --base {release.as_uri()}"
                os.execvpe("sh", ["sh", "-c", script], environment(env))
            os.write(terminal, typed.encode())
            with contextlib.suppress(OSError):
                while os.read(terminal, 4096):
                    pass
            return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])

        command("uname", 'case "$1" in -s) echo Linux ;; -m) echo x86_64 ;; esac')
        command("getconf", 'echo "glibc 2.39"')
        publish("one")
        run.home, run.command, run.publish = home, command, publish
        run.in_terminal, run.environment = in_terminal, environment
        return run

    def test_a_second_run_downloads_only_a_new_runtime(self, machine):
        terminal = machine.home / ".kohakuterrarium" / "runtime" / "terminal"
        # An install of KT 2 may run right now: its files are not touched.
        before = terminal / "python" / "bin" / "python3"
        before.parent.mkdir(parents=True)
        before.touch()

        def runtimes():
            """What each runtime holds, by its folder."""
            marks = terminal.glob("*/bootstrap/marker")
            return {mark.parents[1].name: mark.read_text() for mark in marks}

        first = machine()
        assert first.returncode == 0, first.stderr
        assert DOWNLOADING in first.stdout
        assert "--install --channel stable" in (
            machine.home / "launcher.log"
        ).read_text(encoding="utf-8")

        (one,) = runtimes()
        (terminal / one / "bootstrap" / "marker").write_text("refreshed by self-update")
        again = machine()
        assert again.returncode == 0, again.stderr
        assert DOWNLOADING not in again.stdout
        assert runtimes() == {one: "refreshed by self-update"}

        repaired = machine(KT_TEST_BROKEN="1")
        assert DOWNLOADING in repaired.stdout
        assert sorted(runtimes().values()) == ["one", "refreshed by self-update"]

        digest = machine.publish("two")
        assert DOWNLOADING in machine().stdout
        assert len(runtimes()) == 3 and runtimes()[digest[:12]] == "two"
        assert (terminal / digest[:12] / "archive.sha256").read_text().strip() == digest
        assert before.is_file()
        assert sorted(p.name for p in terminal.parent.iterdir()) == ["terminal"]

    @pytest.mark.parametrize(
        ("shell", "name"),
        [
            ("/bin/bash", ".bashrc"),
            ("/usr/bin/zsh", ".zshrc"),
            ("/usr/bin/fish", ".config/fish/conf.d/kohakuterrarium.fish"),
            ("/bin/dash", ".profile"),
        ],
    )
    def test_one_line_puts_the_commands_on_path_and_can_be_taken_back(
        self, machine, monkeypatch, shell, name
    ):
        for variable in ("ZDOTDIR", "XDG_CONFIG_HOME"):
            monkeypatch.delenv(variable, raising=False)
        file = machine.home / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("alias x=y")
        out = machine(SHELL=shell).stdout
        bin = f"{machine.home}/.local/bin"
        assert f"{bin}/kt serve start for" in out.splitlines()[-1]
        assert str(file) in out
        assert "wrote kt\n" in out and "advice" not in out
        machine(SHELL=shell)
        added = [row for row in file.read_text().splitlines() if PATH_MARK in row]
        assert len(added) == 1 and "$HOME/.local/bin" in added[0]
        if "fish" not in shell:
            check = f'. {file}; printf %s "$PATH"'
            path = subprocess.run(
                ["sh", "-c", check],
                env={"HOME": str(machine.home), "PATH": "/bin"},
                capture_output=True,
                text=True,
            ).stdout
            assert path == f"{machine.home}/.local/bin:/bin"
        assert remove_from_path(machine.home) == [file]
        assert file.read_text().rstrip("\n") == "alias x=y"

    @pytest.mark.parametrize(
        ("there", "chosen"),
        [
            ((), ".bash_profile"),
            ((".profile",), ".profile"),
            ((".bash_login", ".profile"), ".bash_login"),
            ((".bash_profile", ".profile"), ".bash_profile"),
        ],
    )
    def test_bash_on_macos_keeps_reading_the_login_file_it_read(
        self, machine, there, chosen
    ):
        machine.command(
            "uname", 'case "$1" in -s) echo Darwin ;; -m) echo arm64 ;; esac'
        )
        machine.command("sw_vers", "echo 15.0")
        machine.publish("one", "macos-arm64")
        for name in there:
            (machine.home / name).write_text("alias x=y\n")
        out = machine()
        assert out.returncode == 0, out.stderr
        files = {path.name for path in machine.home.glob(".*") if path.is_file()}
        assert files == {*there, chosen}
        assert PATH_MARK in (machine.home / chosen).read_text()
        assert remove_from_path(machine.home) == [machine.home / chosen]

    def test_the_start_file_is_left_alone_on_request(self, machine):
        out = machine(KT_NO_MODIFY_PATH="1", KT_TEST_OLD="/missing").stdout
        assert not (machine.home / ".bashrc").exists()
        assert f"add this line to {machine.home}/.bashrc:" in out
        assert PATH_MARK in out and "/missing" not in out

    @pytest.mark.parametrize("answer", ["0", "1"])
    def test_in_a_terminal_the_setup_opens_and_its_end_is_no_failure(
        self, machine, answer
    ):
        ran = machine.home / "setup.log"
        kt = machine.home / ".local" / "bin" / "kt"
        kt.parent.mkdir(parents=True)
        kt.write_text(
            f'#!/bin/sh\nread typed\necho "$* $typed [${{PYTHONPATH:-}}]" > {ran}\n'
            f"exit {answer}\n"
        )
        kt.chmod(0o755)
        assert machine().returncode == 0
        assert not ran.exists()
        assert machine.in_terminal("hello\n", KT_NO_SETUP="1") == 0
        # another program is this kt: it is not started, and the next run opens the setup
        assert machine.in_terminal("hello\n", KT_TEST_CHECK="3") == 0
        assert not ran.exists()
        assert machine.in_terminal("hello\n") == 0
        assert ran.read_text() == "setup --if-needed hello []\n"

    def test_an_older_kt_that_comes_first_is_told_in_place_of_the_ending(self, machine):
        ending = f"with {machine.home}/.local/bin/kt serve start for the browser.\n"
        # 2 is the answer of a KT that does not know the question
        for code, told in (("0", False), ("2", False), ("3", True)):
            shutil.rmtree(machine.home)
            machine.home.mkdir()
            out = machine(KT_TEST_CHECK=code).stdout
            assert out.endswith("\nolder one first\n" if told else ending)
            assert ("New terminals find the command kt" in out) is not told

    def test_the_last_line_is_short_and_in_the_language_of_the_system(self, machine):
        bin = f"{machine.home}/.local/bin"
        out = machine(ON_PATH=bin, LC_ALL="zh_TW.UTF-8").stdout
        assert out.endswith("\n在終端機使用 KT：kt。在瀏覽器使用：kt serve start。\n")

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
        assert said in result.stderr and "pip install kohakuterrarium" in result.stderr
        assert DOWNLOADING not in result.stdout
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

    @pytest.mark.parametrize(
        ("curl", "env", "helps"),
        [
            ("echo said error; echo 407 000", {}, "NAME:PASSWORD@"),
            ("echo said error; echo 200 403", {}, "to allow releases.example"),
            ("echo SSL certificate; echo; echo 200 000", {}, "SSL_CERT_FILE=/path"),
            ("echo certificate; echo 200 000", {"SSL_CERT_FILE": "/no"}, "there: /no"),
            ("echo could not resolve; echo 000 000", {}, "HTTPS_PROXY=http://HOST"),
            (
                "echo connect to 10.0.0.1:54033 failed after 403 ms; echo 000 000",
                {},
                "HTTPS_PROXY=http://HOST",
            ),
        ],
    )
    def test_a_download_that_fails_says_what_helps(self, machine, curl, env, helps):
        """curl does not name the status when a proxy refuses a wrong password."""
        machine.command("curl", f"{curl}; exit 22")
        result = machine(BASE="https://releases.example", **env)
        assert result.returncode == 1 and helps in result.stderr

    @pytest.mark.parametrize(
        ("system", "status", "of_kt", "follow"),
        [
            ("Darwin", "404", True, True),
            ("Darwin", "000", True, False),
            ("Linux", "404", True, False),
            ("Darwin", "404", False, False),
        ],
    )
    def test_a_mac_is_told_that_its_files_follow_a_release(
        self, machine, system, status, of_kt, follow
    ):
        """Only where a release of KT itself lacks them, not on a lost connection."""
        processor = "arm64" if system == "Darwin" else "x86_64"
        machine.command("uname", f'[ "$1" = -s ] && echo {system} || echo {processor}')
        machine.command("curl", f"echo said error; echo 000 {status}; exit 22")
        releases = "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download"
        result = machine(BASE=releases if of_kt else "https://releases.example")
        assert result.returncode == 1
        assert ("Run the same line again later" in result.stderr) is follow
        assert not list(machine.home.rglob("terminal*"))

    @pytest.mark.parametrize("sources", ["", "china"])
    def test_without_github_the_runtime_comes_in_two_parts(self, machine, sources):
        """Someone in mainland China waits for GitHub, and gets no KT at all."""
        folder = machine.home.parent / "release"
        whole = folder / "kt-runtime-linux-x64.tar.gz"
        parts = []
        for part, name, inside in (
            ("python", "2026/cpython%2B1.tar.gz", "python/bin/python3"),
            ("bootstrap", "kt-bootstrap-linux-x64.tar.gz", "kt-runtime/bootstrap/m"),
        ):
            archive = folder / name.rpartition("/")[2]
            with tarfile.open(archive, "w:gz") as tar:
                info = tarfile.TarInfo(inside)
                info.mode, info.size = 0o755, len(FAKE_PYTHON.encode())
                tar.addfile(info, io.BytesIO(FAKE_PYTHON.encode()))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            parts.append(f"{digest}  {part}  {name}\n")
        (folder / "kt-parts-linux-x64.txt").write_text("".join(parts))
        whole.unlink()
        # The last word before -o is the address: GitHub is silent, the others answer.
        machine.command(
            "curl",
            f"""while [ $# -gt 1 ]; do [ "$2" = -o ] && url="$1" out="$3"; shift; done
echo "$url" >> "$HOME/asked"
case "$url" in *github*) echo "timed out"; echo "000 000"; exit 28 ;; esac
cp "{folder}/${{url##*/}}" "$out" """,
        )
        script = ["sh", str(INSTALL_SH)]
        result = subprocess.run(
            script,
            env=machine.environment({"KT_DOWNLOAD_SOURCES": sources}),
            capture_output=True,
            text=True,
            start_new_session=True,
        )
        assert result.returncode == 0, result.stderr
        assert "python (registry.npmmirror.com)" in result.stdout
        asked = (machine.home / "asked").read_text()
        assert ("github" in asked) is (sources == "")
        terminal = machine.home / ".kohakuterrarium/runtime/terminal"
        assert len(list(terminal.glob("*/bootstrap/m"))) == 1

        # a part that is another file is not taken
        (folder / "cpython%2B1.tar.gz").write_bytes(b"other")
        shutil.rmtree(terminal)
        again = subprocess.run(
            script, env=machine.environment({}), start_new_session=True
        )
        assert again.returncode == 1
        assert not terminal.exists()

    def test_settings_of_this_terminal_only_are_named(self, machine):
        way = {"HTTPS_PROXY": "http://ann:secret@proxy:1", "SSL_CERT_FILE": "/x.pem"}
        (machine.home / ".profile").write_text("export SSL_CERT_FILE=/x.pem\n")
        out = machine(**way).stdout
        assert "in new ones too: HTTPS_PROXY\n" in out and "secret" not in out
        assert "in new ones too" not in machine().stdout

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
        (marker,) = runtime.glob("terminal/*/bootstrap/marker")
        assert marker.read_text() == "one"
        assert sorted(p.name for p in runtime.iterdir()) == ["terminal"]


@pytest.mark.skipif(sys.platform != "win32", reason="the installer of Windows")
class TestInstallPs1:
    def _run(self, tmp_path, body, shell=None, **env):
        source = INSTALL_PS1.read_text(encoding="utf-8")
        functions, call = source.rstrip().rsplit("\n", 1)
        assert call == "Install-KohakuTerrarium"
        script = tmp_path / "run.ps1"
        script.write_text(
            f'$ErrorActionPreference = "Stop"\n{functions}\n$KtRecord = "archive.sha256"\n{body}\n',
            encoding="utf-8",
        )
        shell = shell or shutil.which("powershell") or shutil.which("pwsh")
        return subprocess.run(
            [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            env={**os.environ, **env},
            capture_output=True,
            text=True,
            errors="replace",
            cwd=tmp_path,
            timeout=60,
        )

    def test_what_kt_says_is_read_as_it_writes_it(self, tmp_path):
        """The code page of the window is another one for each language of Windows."""
        code = "import sys; sys.stdout.buffer.write('\\u5df2\\u5beb\\u5165'.encode())"
        body = f"""[Console]::OutputEncoding = [Text.Encoding]::GetEncoding(437)
Show-KtSaid {{ & "{sys.executable}" -c "{code}" | ForEach-Object {{ "length $($_.Length)" }} }}
[Console]::OutputEncoding.CodePage"""
        ran = self._run(tmp_path, body)
        assert ran.stdout.split() == ["length", "3", "437"], ran.stdout + ran.stderr

    @pytest.mark.parametrize("name", ["powershell", "pwsh"])
    def test_a_silent_place_does_not_hold_up_the_next_one(self, tmp_path, name):
        """A wall that takes the connection and never answers looks like this."""
        shell = shutil.which(name)
        if not shell:
            pytest.skip(f"no {name} here")
        with (
            socket.create_server(("127.0.0.1", 0)) as silent,
            socket.create_server(("127.0.0.1", 0)) as answering,
        ):

            def answer():
                there, _ = answering.accept()
                with there:
                    there.recv(4096)
                    there.sendall(
                        b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 4\r\n\r\nhere"
                    )

            threading.Thread(target=answer, daemon=True).start()
            places = ", ".join(
                f'"http://127.0.0.1:{s.getsockname()[1]}/a.txt"'
                for s in (silent, answering)
            )
            body = f"$KtWait = 1\n(Get-KtFirst @({places})).Content"
            result = self._run(tmp_path, body, shell, NO_PROXY="127.0.0.1")
        assert result.stdout.strip() == "here", result.stderr

    def test_a_place_that_is_passed_over_leaves_nothing_on_the_screen(self, tmp_path):
        """The runtime then comes from elsewhere; only when nothing does, this is said."""
        with socket.create_server(("127.0.0.1", 0)) as closed:
            place = f"http://127.0.0.1:{closed.getsockname()[1]}/a.zip"
        body = f"""try {{ Get-KtHurried "{place}" "{tmp_path / "a.zip"}" }} catch {{ $said = "$_" }}
"[screen ends]"
$said"""
        ran = self._run(tmp_path, body, HTTPS_PROXY="")
        assert ran.stderr == "" and ran.stdout.startswith("[screen ends]")
        assert place in ran.stdout and "HTTPS_PROXY" in ran.stdout

    def test_only_a_status_is_taken_for_one(self, tmp_path):
        """A port, or a time in ms, may hold the same digits."""
        body = """Get-KtTrouble "http://a.example/x" "to 10.0.0.1:54033 failed after 403 ms"
Get-KtTrouble "http://a.example/x" "The remote server returned an error: (403) Forbidden."
"""
        first, second = self._run(tmp_path, body).stdout.split("could not")[1:]
        assert "HTTPS_PROXY" in first and "to allow a.example" in second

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

    def test_the_runtime_in_two_parts_takes_no_changed_file(self, tmp_path):
        served, out = tmp_path / "served", tmp_path / "out"
        served.mkdir()
        out.mkdir()
        lines = []
        for part, name, inside in (
            ("python", "2026/cpython%2B1.tar.gz", "python/python.exe"),
            ("bootstrap", "kt-bootstrap-win-x64.zip", "kt-runtime/bootstrap/m"),
        ):
            archive = served / name.rpartition("/")[2]
            if name.endswith("zip"):
                with zipfile.ZipFile(archive, "w") as made:
                    made.writestr(inside, "x")
            else:
                write_member(archive, inside)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            lines.append(f"{digest}  {part}  {name}")
        listed = "`n".join(lines)
        body = f"""function Get-KtFile([string] $uri, [string] $file) {{
    if ($uri -like "*/kt-parts-win-x64.txt") {{ return @{{ Content = "{listed}" }} }}
    if ($uri -like "*npmmirror*" -and $env:KT_TEST_MIRROR) {{ Set-Content $file other; return }}
    Copy-Item -LiteralPath (Join-Path "{served}" ($uri -split "/")[-1]) $file
}}
Get-KtParts "https://site.example" "win-x64" "{out}" """
        first = self._run(tmp_path, body)
        assert first.returncode == 0, first.stderr
        assert "python (registry.npmmirror.com)" in first.stdout
        assert (out / "kt-runtime/python/python.exe").read_text() == "x"
        assert (out / "kt-runtime/bootstrap/m").read_text() == "x"
        again = self._run(tmp_path, body, KT_TEST_MIRROR="1")
        assert "python (github.com)" in again.stdout

    def test_the_last_line_is_in_the_language_of_the_system(self, tmp_path):
        """PowerShell would lose quotes and spaces on the way to a program."""
        say = f'Write-KtWords "{sys.executable}" "{ROOT / "src"}" "Plain: kt."'
        body = f'{say} start "kt=kt" "serve=kt serve start"\n{say} unknown'
        said = self._run(tmp_path, body, LC_ALL="de_DE.UTF-8")
        assert said.stderr.strip() == "KT im Terminal: kt. Im Browser: kt serve start."
        assert said.stdout.strip() == "Plain: kt."

    def test_an_older_kt_that_comes_first_ends_the_installer(self, tmp_path):
        kt = tmp_path / "a b" / "kt.cmd"
        kt.parent.mkdir()
        kt.write_text("@echo off\necho %1 %2 %3 %4\nexit /b %KT_TEST_CHECK%\n")
        for code, other in (("0", "False"), ("2", "False"), ("3", "True")):
            ran = self._run(tmp_path, f'Test-KtOther "{kt}"', KT_TEST_CHECK=code)
            asked, answer = ran.stdout.splitlines()
            assert asked.startswith("shims check --shell") and answer == other
            assert "powershell" in asked or "pwsh" in asked

    def test_only_the_wanted_runtime_that_starts_is_kept(self, tmp_path):
        (tmp_path / "python").mkdir()
        python = tmp_path / "python" / "python.exe"
        (tmp_path / "archive.sha256").write_text("abc\n", encoding="utf-8")
        python.write_bytes(b"not a program")
        # where.exe fails with these arguments, doskey.exe takes any.
        system = Path(os.environ["SystemRoot"]) / "System32"
        check = f'Test-KtRuntime "{tmp_path}"'
        body = f"""{check} "abc"
Copy-Item "{system / "where.exe"}" "{python}"
{check} "abc"
Copy-Item "{system / "doskey.exe"}" "{python}"
{check} "def"
{check} "abc"
"""
        result = self._run(tmp_path, body)
        assert result.stdout.split() == ["False"] * 3 + ["True"], result.stderr


def test_both_installers_record_the_checksum_in_the_same_file():
    names = [
        re.search(pattern, path.read_text(encoding="utf-8"), re.M)[1]
        for pattern, path in (
            (r"^RECORD=(\S+)", INSTALL_SH),
            (r'\$KtRecord = "([^"]+)"', INSTALL_PS1),
        )
    ]
    assert names == ["archive.sha256"] * 2
