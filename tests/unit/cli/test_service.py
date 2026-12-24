"""``kt service`` with systemd units of the whole system."""

import os

import pytest

from kohakuterrarium.cli import service
from kohakuterrarium.cli.commands import build_parser

try:
    import pwd
except ImportError:  # Windows
    pwd = None


class TestResolveConsoleScripts:
    def test_interpreter_native_layout_wins(self, tmp_path, monkeypatch):
        monkeypatch.setattr(service.shutil, "which", lambda _name: None)
        monkeypatch.setattr(service.sys, "exec_prefix", str(tmp_path))
        bin_script = tmp_path / "bin" / "kt"
        windows_script = tmp_path / "Scripts" / "kt.exe"
        bin_script.parent.mkdir()
        windows_script.parent.mkdir()
        bin_script.touch()
        windows_script.touch()

        expected = windows_script if service.os.name == "nt" else bin_script
        assert service._resolve_kt_executable() == str(expected)

    def test_kt_falls_back_to_windows_virtualenv_scripts(self, tmp_path, monkeypatch):
        monkeypatch.setattr(service.shutil, "which", lambda _name: None)
        monkeypatch.setattr(service.sys, "exec_prefix", str(tmp_path))
        executable = tmp_path / "Scripts" / "kt.exe"
        executable.parent.mkdir()
        executable.touch()

        assert service._resolve_kt_executable() == str(executable)

    def test_kt_aio_falls_back_to_windows_virtualenv_scripts(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(service.shutil, "which", lambda _name: None)
        monkeypatch.setattr(service.sys, "exec_prefix", str(tmp_path))
        executable = tmp_path / "Scripts" / "kt-aio.exe"
        executable.parent.mkdir()
        executable.touch()

        assert service._resolve_kt_aio_executable() == str(executable)


posix = pytest.mark.skipif(os.name != "posix", reason="who may enter a folder")
WORKERS = "/var/lib/kohakuterrarium-client/%i"


def _lines(unit: str) -> dict[str, list[str]]:
    """The settings of a unit file, by name."""
    found = {}
    for line in unit.replace("\\\n", "").splitlines():
        name, given, value = line.partition("=")
        if given:
            found.setdefault(name, []).append(" ".join(value.split()))
    return found


def _install_kt_as(monkeypatch, program: str) -> None:
    monkeypatch.setattr(service, "_find_console_script", lambda _name: program)
    monkeypatch.setattr(service.sys, "executable", program)


def _units(home: str) -> list[dict[str, list[str]]]:
    host = service._render_host_unit(
        home_dir=home, http_host="::", http_port=9001, lab_bind="::1:9100"
    )
    return [
        _lines(host),
        _lines(service._render_client_unit(home_dir_base=home)),
        _lines(service._render_all_unit(home_dir=home)),
    ]


def test_a_unit_runs_in_the_folder_it_was_given(monkeypatch):
    _install_kt_as(monkeypatch, "/bin/sh")
    for lines, own in zip(_units("/var/lib/kt/x"), ("", "/%i", ""), strict=True):
        assert lines["DynamicUser"] == ["yes"]
        assert lines["StateDirectory"] == [f"kt/x{own}"]
        assert lines["WorkingDirectory"] == [f"/var/lib/kt/x{own}"]
        assert "ReadWritePaths" not in lines
    host, worker, _all = _units("/srv/kt")
    assert worker["ReadWritePaths"] == worker["WorkingDirectory"] == ["/srv/kt/%i"]
    # systemd gives the folder of this name to the user of the moment.
    assert worker["StateDirectory"] == ["kohakuterrarium-client/%i"]
    assert worker["ExecStartPre"] == [
        f"+/bin/chown -R --reference={WORKERS} /srv/kt/%i"
    ]
    assert "--port 9001 --lab-bind ::1:9100 --home-dir /srv/kt" in host["ExecStart"][0]


@posix
def test_a_program_in_a_closed_home_runs_as_its_owner(tmp_path, monkeypatch):
    tmp_path.chmod(0o750)
    _install_kt_as(monkeypatch, str(tmp_path / "bin" / "kt"))
    me = pwd.getpwuid(os.getuid()).pw_name
    for lines in _units("/var/lib/kt"):
        assert ("User" in lines, "DynamicUser" in lines) == (me != "root", me == "root")
        assert lines.get("User", ["root"]) == [me]


@posix
def test_workers_of_the_system_leave_nothing_behind(tmp_path, monkeypatch, capsys):
    _install_kt_as(monkeypatch, "/bin/sh")
    units, settings, state = tmp_path / "units", tmp_path / "etc", tmp_path / "lib"
    for name, folder in (("SYSTEMD_UNIT_DIR", units), ("SYSTEMD_ENV_DIR", settings)):
        monkeypatch.setattr(service, name, folder)
    monkeypatch.setattr(service, "_require_linux", lambda: None)
    monkeypatch.setattr(service, "_require_root", lambda _role: None)
    monkeypatch.setattr("builtins.input", lambda _question: "y")
    # A systemd that says yes to everything: every unit is running.
    systemctl = tmp_path / "bin" / "systemctl"
    systemctl.parent.mkdir()
    systemctl.write_text("#!/bin/sh\n", encoding="utf-8")
    systemctl.chmod(0o755)
    monkeypatch.setenv("PATH", str(systemctl.parent), prepend=os.pathsep)

    def run(command: str, name: str, *words: str) -> int:
        words = ("service", command, "--client", "--name", name, *words)
        return service.service_cli(build_parser().parse_args(words))

    monkeypatch.setattr(service, "login_entries", lambda: None)
    for name in ("a", "b"):
        where = ("--home-dir", str(state / "kt"), "--host-url", "ws://h")
        assert run("install", name, *where, "--host-token", "s3cret") == 0
        shown = capsys.readouterr().out
        assert "sudo systemctl restart 'kohakuterrarium-client@*.service'" in shown
        # What systemd does: the folder is a link into a private one.
        real = state / "private" / name
        real.mkdir(parents=True)
        (real / "session.kohakutr").touch()
        (state / "kt" / name).rmdir()
        (state / "kt" / name).symlink_to(real)
        wants = units / "multi-user.target.wants"
        wants.mkdir(exist_ok=True)
        (wants / f"kohakuterrarium-client@{name}.service").touch()
    assert "s3cret" not in (units / "kohakuterrarium-client@.service").read_text()
    assert "s3cret" in (settings / "client.env").read_text()

    for name, stays in (("b", True), ("a", False)):
        (
            units / "multi-user.target.wants" / f"kohakuterrarium-client@{name}.service"
        ).unlink()
        assert run("uninstall", name) == 0
        assert (units / "kohakuterrarium-client@.service").exists() is stays
        assert settings.exists() is stays
        assert not (state / "private" / name).exists()
    assert not state.exists() or not [*state.rglob("*")]


class TestRenderEnv:
    def test_env_renders_kv_lines(self):
        env = service._render_env({"KT_HOST_TOKEN": "abc123", "KT_HTTP_PORT": "9001"})
        assert "KT_HOST_TOKEN=abc123" in env
        assert "KT_HTTP_PORT=9001" in env
        assert env.endswith("\n")
