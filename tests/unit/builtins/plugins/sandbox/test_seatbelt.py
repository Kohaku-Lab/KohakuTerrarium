"""Seatbelt profiles and the macOS-only rules they enforce (``sandbox-exec``)."""

import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from kohakuterrarium.builtins.plugins.sandbox import plugin as plugin_mod
from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.builtins.plugins.sandbox import seatbelt
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.modules.sandbox.presets import WORKSPACE


def _seatbelt_usable() -> bool:
    if not seatbelt.seatbelt_available():
        return False
    probe = subprocess.run(
        [seatbelt.SANDBOX_EXEC, "-p", "(version 1)(allow default)", "/usr/bin/true"],
        capture_output=True,
    )
    return probe.returncode == 0


needs_seatbelt = pytest.mark.skipif(
    not _seatbelt_usable(), reason="sandbox-exec is unavailable or nested"
)
posix_paths = pytest.mark.skipif(
    sys.platform == "win32", reason="Seatbelt profiles use POSIX paths and uids"
)


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    """A workspace and a sibling the policy must not let a command write."""
    workspace = tmp_path / "workspace"
    outside = tmp_path / "home"
    workspace.mkdir()
    outside.mkdir()
    (outside / ".zshrc").write_text("export KEEP=1\n", encoding="utf-8")
    # pytest's tmp_path sits under the system temp root, which the profile
    # allows; drop the temp roots so the sibling is genuinely outside.
    monkeypatch.setattr(roots, "temp_roots", lambda: [])
    return workspace, outside


@posix_paths
class TestBuildWriteProfile:
    def test_workspace_level_allows_only_listed_roots(self, tmp_path):
        text = seatbelt.build_write_profile(
            WORKSPACE, tmp_path, write_allow=["~/.cache"]
        )
        lines = text.splitlines()
        assert lines[:3] == ["(version 1)", "(allow default)", "(deny file-write*)"]
        allow, deny, exceptions, execs, lookups, sockets = lines[3:]
        assert allow.startswith("(allow file-write*")
        assert f'(subpath "{os.path.realpath(tmp_path)}")' in allow
        assert '(subpath "/dev")' in allow
        # User caches are ordinary allows, so the deny list still overrides them.
        assert f'(subpath "{Path("~/Library/Caches").expanduser()}")' in allow
        assert deny.startswith("(deny file-write*")
        assert f'(subpath "{Path("~/.ssh").expanduser()}")' in deny
        # The directory entry above a denied path cannot be renamed away.
        assert f'(literal "{Path("~").expanduser()}")' in deny
        # Only the explicitly named exceptions come after the deny list.
        assert exceptions == (
            f'(allow file-write* (subpath "{Path("~/.cache").expanduser()}"))'
        )
        assert execs.startswith("(deny process-exec")
        assert '(literal "/usr/bin/osascript")' in execs
        assert lookups.startswith("(deny mach-lookup")
        assert sockets.startswith("(deny network-outbound")
        assert f'(subpath "{Path("~/.docker/run").expanduser()}")' in sockets
        assert f'(subpath "{Path("~/.orbstack/run").expanduser()}")' in sockets

    def test_tmux_sockets_follow_tmux_tmpdir(self, tmp_path, monkeypatch):
        monkeypatch.setenv("TMUX_TMPDIR", "/var/tmux-sockets")
        text = seatbelt.build_write_profile(WORKSPACE, tmp_path)
        assert f'(subpath "/var/tmux-sockets/tmux-{os.getuid()}")' in text
        assert f'(subpath "/tmp/tmux-{os.getuid()}")' in text

    def test_broad_level_keeps_only_the_deny_list(self, tmp_path):
        text = seatbelt.build_write_profile(
            WORKSPACE.with_overrides(fs_write="broad"), tmp_path, write_allow=[]
        )
        assert "(deny file-write*)\n" not in text
        assert "(allow file-write*" not in text
        assert f'(subpath "{Path("~/.zshrc").expanduser()}")' in text

    def test_deny_level_allows_devices_only(self, tmp_path):
        text = seatbelt.build_write_profile(
            WORKSPACE.with_overrides(fs_write="deny"),
            tmp_path,
            write_allow=["~/.cache"],
        )
        allows = [line for line in text.splitlines() if line.startswith("(allow ")]
        assert allows == ["(allow default)", '(allow file-write* (subpath "/dev"))']
        assert str(tmp_path) not in text

    def test_hosts_without_posix_uids_skip_the_tmux_rule(self, tmp_path, monkeypatch):
        monkeypatch.delattr(seatbelt.os, "getuid")
        text = seatbelt.build_write_profile(WORKSPACE, tmp_path)
        assert "tmux-" not in text
        assert "(deny network-outbound" in text

    def test_closed_ports_are_refused_on_every_host(self, tmp_path):
        text = seatbelt.build_write_profile(
            WORKSPACE, tmp_path, closed_ports=[8001, 8848]
        )
        assert (
            '(deny network-outbound (remote tcp "*:8001") (remote tcp "*:8848"))'
            in text
        )
        assert "remote tcp" not in seatbelt.build_write_profile(WORKSPACE, tmp_path)

    def test_paths_are_quoted_for_the_profile_language(self, tmp_path):
        odd = tmp_path / 'we"ird'
        text = seatbelt.build_write_profile(WORKSPACE, odd, write_allow=[])
        assert '(subpath "' + str(odd).replace('"', '\\"') + '")' in text


@needs_seatbelt
class TestSeatbeltOnlyRules:
    @pytest.mark.parametrize(
        "argv",
        [["/usr/bin/osascript", "-e", "return 1"], ["/bin/launchctl", "list"]],
    )
    async def test_launchers_that_escape_the_sandbox_are_refused(self, dirs, argv):
        workspace, _ = dirs
        result = await SandboxPlugin().run_subprocess_exec(
            argv, cwd=workspace, timeout=30
        )
        assert result["returncode"] != 0
        assert b"Operation not permitted" in result["stderr"]

    async def test_control_sockets_cannot_be_reached(self, dirs, monkeypatch):
        workspace, _ = dirs
        # AF_UNIX paths are short; keep the socket near the filesystem root.
        sock_dir = Path(tempfile.mkdtemp(prefix="kts", dir="/tmp"))
        sock_path = sock_dir / "d.sock"
        monkeypatch.setattr(seatbelt, "_CONTROL_SOCKETS", (str(sock_dir),))
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(sock_path))
        server.listen(1)
        try:
            probe = (
                "import socket, sys\n"
                "s = socket.socket(socket.AF_UNIX)\n"
                "s.connect(sys.argv[1])\n"
            )
            result = await SandboxPlugin().run_subprocess_exec(
                [sys.executable, "-c", probe, str(sock_path)],
                cwd=workspace,
                timeout=30,
            )
        finally:
            server.close()
            sock_path.unlink()
            sock_dir.rmdir()
        assert result["returncode"] != 0
        assert b"Operation not permitted" in result["stderr"]

    async def test_a_closed_port_cannot_be_connected_to(self, dirs, monkeypatch):
        workspace, _ = dirs
        with socket.socket() as closed, socket.socket() as open_:
            for listener in (closed, open_):
                listener.bind(("127.0.0.1", 0))
                listener.listen(1)
            closed_port, open_port = (s.getsockname()[1] for s in (closed, open_))
            monkeypatch.setattr(plugin_mod, "host_api_ports", lambda: (closed_port,))
            script = (
                "import socket,sys\n"
                "for port in sys.argv[1:]:\n"
                "    try:\n"
                "        socket.create_connection(('127.0.0.1', int(port)), 5).close()\n"
                "        print(port, 'open')\n"
                "    except OSError as exc:\n"
                "        print(port, 'refused', exc.errno)\n"
            )
            result = await SandboxPlugin().run_subprocess_exec(
                [sys.executable, "-c", script, str(closed_port), str(open_port)],
                cwd=workspace,
                timeout=30,
            )
        lines = result["stdout"].decode().split("\n")
        assert lines[0].startswith(f"{closed_port} refused")
        assert lines[1] == f"{open_port} open"


class TestInsideAnotherSandbox:
    """A process that already runs under Seatbelt cannot apply a profile."""

    @pytest.fixture(autouse=True)
    def fresh_probe(self):
        seatbelt._profile_applies.cache_clear()
        yield
        seatbelt._profile_applies.cache_clear()

    def _on_macos(self, monkeypatch, run):
        monkeypatch.setattr(seatbelt.sys, "platform", "darwin")
        monkeypatch.setattr(seatbelt.shutil, "which", lambda name: name)
        monkeypatch.setattr(seatbelt.subprocess, "run", run)

    def test_a_refused_profile_means_seatbelt_is_unavailable(self, monkeypatch):
        calls = []

        def refused(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 71, b"", b"sandbox_apply")

        self._on_macos(monkeypatch, refused)
        assert seatbelt.seatbelt_available() is False
        assert seatbelt.seatbelt_available() is False
        assert len(calls) == 1
        assert calls[0][:2] == [seatbelt.SANDBOX_EXEC, "-p"]

    def test_an_applied_profile_means_seatbelt_is_available(self, monkeypatch):
        self._on_macos(
            monkeypatch, lambda argv, **kw: subprocess.CompletedProcess(argv, 0)
        )
        assert seatbelt.seatbelt_available() is True

    @pytest.mark.parametrize(
        "error", [OSError("gone"), subprocess.TimeoutExpired("sandbox-exec", 10)]
    )
    def test_a_probe_that_cannot_run_means_unavailable(self, monkeypatch, error):
        def broken(argv, **kwargs):
            raise error

        self._on_macos(monkeypatch, broken)
        assert seatbelt.seatbelt_available() is False

    def test_other_platforms_never_probe(self, monkeypatch):
        monkeypatch.setattr(seatbelt.sys, "platform", "linux")
        monkeypatch.setattr(
            seatbelt.subprocess, "run", lambda *a, **k: pytest.fail("probed")
        )
        assert seatbelt.seatbelt_available() is False

    @needs_seatbelt
    async def test_a_nested_sandbox_runs_commands_under_the_outer_confinement(
        self, tmp_path
    ):
        workspace = tmp_path / "workspace"
        outside = tmp_path / "outside"
        workspace.mkdir()
        outside.mkdir()
        script = (
            "import asyncio, sys\n"
            "from kohakuterrarium.builtins.plugins.sandbox import seatbelt\n"
            "from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin\n"
            "async def touch(path):\n"
            "    result = await SandboxPlugin(fs_write='broad').run_subprocess_exec(\n"
            "        ['/usr/bin/touch', path], cwd=sys.argv[1], timeout=30)\n"
            "    return result['returncode'], result['stderr'].decode()\n"
            "print('available', seatbelt.seatbelt_available())\n"
            "print('inside', asyncio.run(touch(sys.argv[1] + '/in.txt'))[0])\n"
            "code, err = asyncio.run(touch(sys.argv[2] + '/out.txt'))\n"
            "print('outside', code, 'sandbox_apply' in err)\n"
        )
        real = os.path.realpath(workspace)
        outer = (
            "(version 1)(allow default)(deny file-write*)"
            f'(allow file-write* (subpath "{real}") (subpath "/dev"))'
        )
        env = {**os.environ, "KT_LOG_STDERR": ""}
        env.pop("KT_LOG_STDERR")
        nested = subprocess.run(
            [
                seatbelt.SANDBOX_EXEC,
                "-p",
                outer,
                sys.executable,
                "-c",
                script,
                real,
                os.path.realpath(outside),
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=120,
        )
        lines = [line for line in nested.stdout.splitlines() if line]
        assert lines[-3:] == ["available False", "inside 0", "outside 1 False"], (
            nested.stdout + nested.stderr
        )
        assert (workspace / "in.txt").exists()
        assert not (outside / "out.txt").exists()
