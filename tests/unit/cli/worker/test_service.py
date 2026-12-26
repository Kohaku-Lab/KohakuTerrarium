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
    host = service._render_host_unit(home_dir=home, http_port=9001, lab_bind="::1:9100")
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


OPEN = "Other computers can open"
CLOSED = "Only this computer can open"
FROM_2_2 = "KT 2.2 set that"


@pytest.mark.parametrize(
    ("unit", "env", "options", "page", "told"),
    [
        ("", "", "", "", (CLOSED,)),
        ("", "", "--http-host 0.0.0.0", "0.0.0.0", (OPEN,)),
        # What 2.2 wrote for everybody is no choice; what it did not write is one.
        ("--host 0.0.0.0", "", "", "", (FROM_2_2, CLOSED)),
        ("--host 0.0.0.0", "KT_HTTP_HOST=0.0.0.0", "", "0.0.0.0", (OPEN,)),
        ("--host 0.0.0.0", "", "--http-host 0.0.0.0", "0.0.0.0", (OPEN,)),
        ("--host 10.0.0.5", "", "", "10.0.0.5", (OPEN,)),
        ("--host 127.0.0.1", "", "", "127.0.0.1", (CLOSED,)),
        ("", "# mine\nKT_HTTP_HOST=::", "", "::", (OPEN,)),
    ],
)
def test_a_new_install_keeps_the_addresses_somebody_gave(
    tmp_path, monkeypatch, capsys, unit, env, options, page, told
):
    _install_kt_as(monkeypatch, "/bin/sh")
    for name in ("SYSTEMD_UNIT_DIR", "SYSTEMD_ENV_DIR"):
        monkeypatch.setattr(service, name, tmp_path)
    monkeypatch.setattr(service, "_systemctl", lambda *_: 0)
    monkeypatch.setattr(service, "_print_restart", lambda _units: None)
    monkeypatch.setattr(service, "_require_linux", lambda: None)
    monkeypatch.setattr(service, "_require_root", lambda _role: None)
    unit_file, env_file = tmp_path / service.UNIT_HOST, tmp_path / service.ENV_HOST
    if unit:
        start = f"/bin/kt serve start \\\n    {unit} --port 9001 \\\n"
        start += "    --lab-bind 127.0.0.1:8100"
        unit_file.write_text(f"[Service]\nExecStart={start}\n", encoding="utf-8")
    token = "KT_HOST_TOKEN=t0ken\n" if unit else ""
    env_file.write_text(f"{env}\n{token}KT_LOG_LEVEL=DEBUG\n", encoding="utf-8")

    home = f"--home-dir {(tmp_path / 'home').as_posix()}"
    words = f"service install --host {home} {options}".split()
    assert service.service_cli(build_parser().parse_args(words)) == 0
    [start] = _lines(unit_file.read_text(encoding="utf-8"))["ExecStart"]
    port, workers = (9001, "127.0.0.1") if unit else (8001, "0.0.0.0")
    assert f"foreground --port {port} --lab-bind {workers}:8100 " in start
    settings = env_file.read_text(encoding="utf-8")
    assert settings.count("KT_HTTP_HOST=") == bool(page)
    assert f"KT_HTTP_HOST={page}\n" in settings or not page
    assert "KT_LOG_LEVEL=DEBUG\n" in settings and ("# mine" in env) == (
        "# mine" in settings
    )
    # Workers hold the token, so another one is made only where there is none.
    assert (token in settings) and settings.count("KT_HOST_TOKEN=") == 1
    shown = capsys.readouterr().out
    assert ("t0ken" in shown) is bool(unit)
    assert ("New token for the workers" in shown) is not bool(unit)
    assert [line for line in (FROM_2_2, OPEN, CLOSED) if line in shown] == list(told)

    status = build_parser().parse_args(["service", "status", "--host"])
    assert service.service_cli(status) == 0
    assert told[-1] in capsys.readouterr().out


def test_the_status_reads_what_the_service_will_start_with(
    tmp_path, monkeypatch, capsys
):
    for name in ("SYSTEMD_UNIT_DIR", "SYSTEMD_ENV_DIR"):
        monkeypatch.setattr(service, name, tmp_path)
    monkeypatch.setattr(service, "_systemctl", lambda *_: 3)
    monkeypatch.setattr(service, "_require_linux", lambda: None)
    status = build_parser().parse_args(["service", "status", "--all"])

    def shown() -> str:
        assert service.service_cli(status) == 3
        return capsys.readouterr().out.strip()

    assert shown() == ""
    unit = f"[Service]\nWorkingDirectory={tmp_path}\nExecStart=/bin/kt-aio\n"
    (tmp_path / service.UNIT_ALL).write_text(unit, encoding="utf-8")
    assert "KT_HTTP_HOST=0.0.0.0" in shown() and CLOSED not in shown()[1:]
    settings = tmp_path / "all.yaml"
    settings.write_text("http: {host: 0.0.0.0}\n", encoding="utf-8")
    assert OPEN in shown() and "all.yaml" in shown()
    (tmp_path / service.ENV_ALL).write_text("KT_HTTP_HOST='127.0.0.1'\n", "utf-8")
    assert CLOSED in shown() and "all.env" in shown()


@pytest.mark.parametrize("role", ["host", "all", "client"])
def test_a_new_install_stays_in_the_folder_of_the_old_one(tmp_path, monkeypatch, role):
    _install_kt_as(monkeypatch, "/bin/sh")
    for name in ("SYSTEMD_UNIT_DIR", "SYSTEMD_ENV_DIR"):
        monkeypatch.setattr(service, name, tmp_path)
    monkeypatch.setattr(service, "_systemctl", lambda *_: 0)
    monkeypatch.setattr(service, "_print_restart", lambda _units: None)
    monkeypatch.setattr(service, "_require_linux", lambda: None)
    monkeypatch.setattr(service, "_require_root", lambda _role: None)
    monkeypatch.setattr(service, "login_entries", lambda: None)
    words = f"service install --{role} --host-token t --host-url ws://h".split()
    unit_file = tmp_path / service._service(role, "").unit_file
    folders = []
    for given in ([], ["--home-dir", (tmp_path / "a").as_posix()], []):
        assert service.service_cli(build_parser().parse_args([*words, *given])) == 0
        lines = _lines(unit_file.read_text(encoding="utf-8"))
        folders += lines["WorkingDirectory"]
        # What looks for the home of its user finds the folder of the service.
        if "DynamicUser" in lines:
            assert f"HOME={folders[-1]}" in lines["Environment"]
    own = "/%i" if role == "client" else ""
    assert folders[1:] == [f"{(tmp_path / 'a').as_posix()}{own}"] * 2 != folders[:1] * 2
