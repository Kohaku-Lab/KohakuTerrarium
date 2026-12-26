"""``kt service`` with systemd units of the whole system."""

import os

import pytest

from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.worker import service

try:
    import pwd
except ImportError:  # Windows
    pwd = None


@pytest.mark.parametrize(
    ("there", "name", "found"),
    [
        (("bin/kt", "Scripts/kt.exe"), "kt", None),
        (("Scripts/kt.exe",), "kt", "Scripts/kt.exe"),
        (("Scripts/kt-aio.exe",), "kt-aio", "Scripts/kt-aio.exe"),
    ],
)
def test_the_program_of_the_running_python_is_taken(
    tmp_path, monkeypatch, there, name, found
):
    monkeypatch.setattr(service.shutil, "which", lambda _name: None)
    monkeypatch.setattr(service.sys, "exec_prefix", str(tmp_path))
    for place in there:
        (tmp_path / place).parent.mkdir()
        (tmp_path / place).touch()
    found = found or there[os.name == "nt"]
    resolve = {
        "kt": service._resolve_kt_executable,
        "kt-aio": service._resolve_kt_aio_executable,
    }
    assert resolve[name]() == str(tmp_path / found)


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


@pytest.mark.parametrize("given", [None, "0.0.0.0"])
def test_a_page_is_open_to_others_only_when_the_installer_was_told(
    tmp_path, monkeypatch, given
):
    _install_kt_as(monkeypatch, "/bin/sh")
    option = ["--http-host", given] if given else []
    written = {}
    for role, install in (
        ("--host", service._install_host),
        ("--all", service._install_all),
    ):
        args = build_parser().parse_args(["service", "install", role, *option])
        assert install(args, out_dir=tmp_path, install=False) == 0
    for file in tmp_path.iterdir():
        written[file.name] = file.read_text(encoding="utf-8")
    [start] = _lines(written["kohakuterrarium-host.service"])["ExecStart"]
    assert ("--host 0.0.0.0 " in start) is bool(given)
    assert "--lab-bind 0.0.0.0:8100 " in start
    # The other one starts with what its settings file says.
    assert ("KT_HTTP_HOST=0.0.0.0" in written.get("all.env", "")) is bool(given)
