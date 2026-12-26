"""``kt service`` — install / uninstall / status / edit systemd units.

``--client`` of a user who is logged in goes to :mod:`login_service`; the rest is for
Linux and needs root.
Fills in the templates of ``kohakuterrarium/packaging/systemd/``, writes the result to
``/etc/systemd/system/``, and runs ``systemctl daemon-reload``.

Three roles:

- ``--host``   → ``kohakuterrarium-host.service``
- ``--client`` → ``kohakuterrarium-client@.service`` (instance template;
                 ``--name`` becomes the instance suffix when starting)
- ``--all``    → ``kohakuterrarium-all.service`` (one-process AIO)

Use ``--no-install`` to render the files into the CWD without
touching ``/etc/systemd/system/`` — useful for review or for shipping
the rendered units via a configuration-management tool (Ansible,
puppet) instead of letting the installer touch root paths.
"""

import argparse
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import pwd
except ImportError:  # Windows
    pwd = None

import kohakuterrarium
from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.worker.login_service import (
    join_cli,
    login_service_cli,
    starts_at_login,
)
from kohakuterrarium.cli.worker.service_page import (
    EVERY_NETWORK,
    OldAddresses,
    print_how_to_open,
    print_who_gets_in,
    setting_in,
    with_kept_lines,
)
from kohakuterrarium.hosting.at_login.entries import UserUnits, login_entries
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Keep system paths and unit names centralized for rendering and operator output.
SYSTEMD_UNIT_DIR = Path("/etc/systemd/system")
SYSTEMD_ENV_DIR = Path("/etc/kohakuterrarium")
UNIT_HOST = "kohakuterrarium-host.service"
UNIT_CLIENT_TEMPLATE = "kohakuterrarium-client@.service"
UNIT_ALL = "kohakuterrarium-all.service"
ENV_HOST = "host.env"
ENV_CLIENT = "client.env"
ENV_ALL = "all.env"
DEFAULT_HOME_HOST = "/var/lib/kohakuterrarium-host"
DEFAULT_HOME_CLIENT_BASE = "/var/lib/kohakuterrarium-client"
DEFAULT_HOME_ALL = "/var/lib/kohakuterrarium"
# Below it systemd itself makes the folder of a service and gives it its owner.
STATE_ROOT = "/var/lib/"

_TEMPLATES = Path(kohakuterrarium.__file__).resolve().parent / "packaging" / "systemd"


def _is_supported_platform() -> bool:
    """Return whether systemd service management is supported."""
    return sys.platform.startswith("linux")


def _read_template(name: str) -> str:
    """The text of one unit template."""
    return (_TEMPLATES / name).read_text(encoding="utf-8")


def _find_console_script(name: str) -> str | None:
    """Find a console script on PATH, beside the running interpreter or with the sudoer."""
    found = shutil.which(name)
    if found:
        return found

    bin_script = Path(sys.exec_prefix) / "bin" / name
    windows_script = Path(sys.exec_prefix) / "Scripts" / f"{name}.exe"
    candidates = (
        (windows_script, bin_script)
        if os.name == "nt"
        else (bin_script, windows_script)
    )
    if sudoer := os.environ.get("SUDO_USER"):
        home = Path(os.path.expanduser(f"~{sudoer}"))
        candidates = (*candidates, home / ".local" / "bin" / name)
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


@dataclass(frozen=True)
class Service:
    """One role of ``kt service``: its unit, its settings file and its folder."""

    unit_file: str
    env_file: str
    home: str
    # The one unit to act on, and all units that read the same settings.
    unit: str
    units: str


def _service(role: str, name: str) -> Service:
    match role:
        case "host":
            return Service(UNIT_HOST, ENV_HOST, DEFAULT_HOME_HOST, UNIT_HOST, UNIT_HOST)
        case "all":
            return Service(UNIT_ALL, ENV_ALL, DEFAULT_HOME_ALL, UNIT_ALL, UNIT_ALL)
        case _:
            unit = UNIT_CLIENT_TEMPLATE.replace("@", f"@{name}")
            units = UNIT_CLIENT_TEMPLATE.replace("@", "@*")
            home = f"{DEFAULT_HOME_CLIENT_BASE}/%i"
            return Service(UNIT_CLIENT_TEMPLATE, ENV_CLIENT, home, unit, units)


def _closed_folder(program: str) -> Path | None:
    """The first folder on the way to ``program`` or its Python that others cannot enter."""
    for start in (
        Path(program),
        Path(program).resolve(),
        Path(sys.executable).resolve(),
    ):
        for folder in reversed(start.parents):
            if folder.is_dir() and not folder.stat().st_mode & 0o001:
                return folder
    return None


def _account_for(program: str) -> str:
    """The user a service has to run as to reach ``program``; empty for any user."""
    folder = _closed_folder(program) if os.name == "posix" else None
    if folder is None:
        return ""
    owner = pwd.getpwuid(folder.stat().st_uid).pw_name
    if owner == "root":
        print(
            say(
                "Only root can enter {folder}, so the service cannot start "
                "KohakuTerrarium. Install it where every user can read it.",
                folder=folder,
            ),
            file=sys.stderr,
        )
        return ""
    return owner


def _render_place(home: str, default: str, program: str) -> str:
    """The lines of a unit that say who runs it and which folder is its own."""
    account = _account_for(program)
    lines = [f"User={account}" if account else "DynamicUser=yes"]
    own = home if home.startswith(STATE_ROOT) else default
    if home == own or not account:
        lines.append(f"StateDirectory={own.removeprefix(STATE_ROOT)}")
    if home != own:
        lines.append(f"ReadWritePaths={home}")
        if not account:
            # The user of a service is another one after each start.
            lines.append(f"ExecStartPre=+/bin/chown -R --reference={own} {home}")
    lines += [f"WorkingDirectory={home}", f"Environment=KT_CONFIG_DIR={home}"]
    if not account:
        # The user of a service has no home, or one it may not write to.
        lines.append(f"Environment=HOME={home}")
    return "\n".join(lines)


def _make_home(home: str, program: str) -> None:
    """Make a folder that systemd does not make by itself."""
    if home.startswith(STATE_ROOT):
        return
    Path(home).mkdir(parents=True, exist_ok=True)
    if account := _account_for(program):
        shutil.chown(home, account)


def _console_script(name: str) -> str:
    """Absolute path to the console script ``name``; the command ends without it."""
    if found := _find_console_script(name):
        return found
    missing = (
        "The command {name} was not found. Install KohakuTerrarium so that it is on "
        "PATH, then run this again."
    )
    print(say(missing, name=name), file=sys.stderr)
    raise SystemExit(1)


def _resolve_kt_executable() -> str:
    """Absolute path to the ``kt`` console script."""
    return _console_script("kt")


def _resolve_kt_aio_executable() -> str:
    """Absolute path to the ``kt-aio`` console script."""
    return _console_script("kt-aio")


def _render_host_unit(*, home_dir: str, http_port: int | str, lab_bind: str) -> str:
    """Render the lab-host systemd unit."""
    template = _read_template("kohakuterrarium-host.service.template")
    kt_bin = _resolve_kt_executable()
    return template.format(
        kt_bin=kt_bin,
        place=_render_place(home_dir, DEFAULT_HOME_HOST, kt_bin),
        home_dir=home_dir,
        http_port=http_port,
        lab_bind=lab_bind,
    )


def _render_client_unit(*, home_dir_base: str) -> str:
    """Render the lab-client systemd template unit."""
    template = _read_template("kohakuterrarium-client@.service.template")
    kt_bin = _resolve_kt_executable()
    return template.format(
        kt_bin=kt_bin,
        place=_render_place(
            f"{home_dir_base}/%i", f"{DEFAULT_HOME_CLIENT_BASE}/%i", kt_bin
        ),
        home_dir_base=home_dir_base,
    )


def _render_all_unit(*, home_dir: str) -> str:
    """Render the all-in-one systemd unit."""
    template = _read_template("kohakuterrarium-all.service.template")
    kt_aio_bin = _resolve_kt_aio_executable()
    return template.format(
        kt_aio_bin=kt_aio_bin,
        place=_render_place(home_dir, DEFAULT_HOME_ALL, kt_aio_bin),
        home_dir=home_dir,
    )


def _require_linux() -> None:
    """Exit when service management is requested off Linux."""
    if not _is_supported_platform():
        print(
            say(
                "On Windows and macOS `kt service` keeps workers (--client). For a host "
                "use the Docker images ({page}), or run {command}",
                page="docs/en/guides/deployment-docker.md",
                command="kt serve start --mode lab-host",
            ),
            file=sys.stderr,
        )
        raise SystemExit(2)


def _require_root(role: str) -> None:
    """Exit when installation lacks permission to write system paths."""
    if os.geteuid() != 0:
        again = shlex.join([_find_console_script("kt") or "kt", *sys.argv[1:]])
        print(
            say(
                "A service of the whole computer needs root. Run it again as: {command}",
                command=f"sudo {again}",
            ),
            file=sys.stderr,
        )
        if role == "client":
            print(
                say(
                    "A worker that starts when you log in needs no root, but a login of "
                    "your own with systemd: at the screen or over ssh, not with su."
                ),
                file=sys.stderr,
            )
        raise SystemExit(2)


def _write_unit_and_env(
    *,
    unit_name: str,
    unit_content: str,
    env_name: str,
    env: dict[str, str],
    install: bool,
    out_dir: Path,
) -> list[Path]:
    """Write unit + env to ``out_dir``. Returns the paths written.

    An installed settings file keeps the lines that ``env`` does not replace.

    When ``install=True`` and ``out_dir`` is the real systemd dir, we
    copy through a temp file + ``os.replace`` so a half-written unit
    can never be picked up by ``daemon-reload``.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    unit_target = out_dir / unit_name
    _atomic_write(unit_target, unit_content, mode=0o644)
    written.append(unit_target)

    if env:
        env_dir = SYSTEMD_ENV_DIR if install else out_dir
        env_dir.mkdir(parents=True, exist_ok=True)
        env_target = env_dir / env_name
        old = env_target if install else Path(os.devnull)
        _atomic_write(env_target, with_kept_lines(old, env), mode=0o600)
        written.append(env_target)

    return written


def _atomic_write(path: Path, content: str, *, mode: int) -> None:
    """Replace a file atomically with the requested mode."""
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _systemctl(*args: str) -> int:
    """Run systemctl with visible operator logging."""
    cmd = ["systemctl", *args]
    print(f"[service] {' '.join(cmd)}", file=sys.stderr)
    return subprocess.call(cmd)


def _print_post_install(unit_full_name: str) -> None:
    """Print enablement, log, and status commands for an installed unit."""
    print(f"\n{say('Unit installed: {name}', name=unit_full_name)}\n")
    print(say("Start it now, and with the computer:"))
    print(f"  sudo systemctl enable --now {unit_full_name}")
    print(say("Follow its log:"))
    print(f"  journalctl -fu {unit_full_name}")
    print(say("See how it is:"))
    print(f"  systemctl status {unit_full_name}")
    _print_restart(unit_full_name)
    print()


def _print_restart(units: str) -> None:
    """Say how units that run already come to use what was just installed."""
    if subprocess.call(["systemctl", "is-active", "--quiet", units]) == 0:
        print(
            say(
                "It runs already, with the settings of before. To use the new ones now:"
            )
        )
        print(f"  sudo systemctl restart '{units}'")


def _print_who_gets_in(role: str) -> None:
    """Say who can open the page of an installed host."""
    service = _service(role, "")
    unit_file = SYSTEMD_UNIT_DIR / service.unit_file
    home = _home_in(unit_file) or service.home
    print_who_gets_in(role, unit_file, SYSTEMD_ENV_DIR / service.env_file, home)


def _tell_written(files: list[Path]) -> None:
    """Say which files were written without an install; how to install them follows."""
    print(say("Written, but not installed:"))
    for file in files:
        print(f"  {file}")
    print(f"\n{say('To install it by hand:')}")


def _cmd_install(args: argparse.Namespace) -> int:
    """Install or render the requested service role."""
    _require_linux()
    if not args.no_install:
        _require_root(args.role)

    out_dir = SYSTEMD_UNIT_DIR if not args.no_install else Path.cwd()
    install = not args.no_install

    if args.role == "host":
        return _install_host(args, out_dir=out_dir, install=install)
    if args.role == "client":
        return _install_client(args, out_dir=out_dir, install=install)
    if args.role == "all":
        return _install_all(args, out_dir=out_dir, install=install)
    which = say("Say which one: {choices}", choices="--host, --client, --all")
    print(which, file=sys.stderr)
    return 2


def _home_for(args: argparse.Namespace, *, install: bool) -> str:
    """The folder that was asked for, else the one of the installed service."""
    service = _service(args.role, args.name)
    old = _home_in(SYSTEMD_UNIT_DIR / service.unit_file) if install else ""
    return args.home_dir or (old or service.home).removesuffix("/%i")


def _install_host(args, *, out_dir: Path, install: bool) -> int:
    """Install or render the lab-host unit and environment."""
    home_dir = _home_for(args, install=install)
    env_file = SYSTEMD_ENV_DIR / ENV_HOST
    old = OldAddresses.of(SYSTEMD_UNIT_DIR / UNIT_HOST) if install else OldAddresses()
    kept = setting_in(env_file, "KT_HOST_TOKEN") if install else ""
    token = args.host_token or kept or secrets.token_hex(24)

    unit = _render_host_unit(
        home_dir=home_dir,
        http_port=args.http_port or old.port or 8001,
        lab_bind=args.lab_bind or old.workers or "0.0.0.0:8100",
    )
    env = {"KT_HOST_TOKEN": token}
    if http_host := args.http_host or old.page_given:
        env["KT_HTTP_HOST"] = http_host

    written = _write_unit_and_env(
        unit_name=UNIT_HOST,
        unit_content=unit,
        env_name=ENV_HOST,
        env=env,
        install=install,
        out_dir=out_dir,
    )

    if not install:
        _tell_written(written)
        print(f"  sudo cp {written[0]} {SYSTEMD_UNIT_DIR}/")
        if len(written) > 1:
            print(f"  sudo cp {written[1]} {SYSTEMD_ENV_DIR}/")
        print("  sudo systemctl daemon-reload")
        if not args.http_host:
            print()
            print_how_to_open(SYSTEMD_ENV_DIR / ENV_HOST)
        return 0

    _make_home(home_dir, _resolve_kt_executable())
    _systemctl("daemon-reload")
    if args.host_token:
        told = "Token for the workers, keep it: {token}"
    elif kept:
        told = (
            "The token for the workers is the same as before: {token}\n"
            "To set another one, add --host-token."
        )
    else:
        told = "New token for the workers, keep it: {token}"
    print(f"\n{say(told, token=token)}\n")
    _print_post_install("kohakuterrarium-host.service")
    if old.page == EVERY_NETWORK and not setting_in(env_file, "KT_HTTP_HOST"):
        print(
            say(
                "The service listened at 0.0.0.0. KT 2.2 set that also when nobody "
                "asked for it, so it was not taken over."
            )
        )
    _print_who_gets_in("host")
    return 0


def _install_client(args, *, out_dir: Path, install: bool) -> int:
    """Install or render a lab-client template and environment."""
    if not args.host_url:
        print(say("{flag} is needed.", flag="--host-url"), file=sys.stderr)
        return 2
    if not args.host_token:
        print(say("{flag} is needed.", flag="--host-token"), file=sys.stderr)
        return 2

    home_base = _home_for(args, install=install)
    unit = _render_client_unit(home_dir_base=home_base)
    env = {"KT_HOST_URL": args.host_url, "KT_HOST_TOKEN": args.host_token}

    written = _write_unit_and_env(
        unit_name=UNIT_CLIENT_TEMPLATE,
        unit_content=unit,
        env_name=ENV_CLIENT,
        env=env,
        install=install,
        out_dir=out_dir,
    )

    if not install:
        _tell_written(written)
        print(f"  sudo cp {written[0]} {SYSTEMD_UNIT_DIR}/")
        if len(written) > 1:
            print(f"  sudo cp {written[1]} {SYSTEMD_ENV_DIR}/")
        print("  sudo systemctl daemon-reload")
        print(f"  sudo systemctl enable --now kohakuterrarium-client@{args.name}")
        return 0

    _make_home(f"{home_base}/{args.name}", _resolve_kt_executable())
    _systemctl("daemon-reload")
    print(f"\n{say('Name of the worker: {name}', name=args.name)}\n")
    print(say("Start it now, and with the computer:"))
    print(f"  sudo systemctl enable --now kohakuterrarium-client@{args.name}")
    print(say("Follow its log:"))
    print(f"  journalctl -fu kohakuterrarium-client@{args.name}")
    _print_restart(_service("client", args.name).units)
    print()
    return 0


def _install_all(args, *, out_dir: Path, install: bool) -> int:
    """Install or render the all-in-one unit and optional environment."""
    home_dir = _home_for(args, install=install)
    unit = _render_all_unit(home_dir=home_dir)

    env_pairs: dict[str, str] = {}
    if args.host_token:
        env_pairs["KT_HOST_TOKEN"] = args.host_token
    if args.lab_bind:
        env_pairs["KT_LAB_BIND"] = args.lab_bind
    if args.http_host:
        env_pairs["KT_HTTP_HOST"] = args.http_host
    if args.http_port:
        env_pairs["KT_HTTP_PORT"] = str(args.http_port)

    written = _write_unit_and_env(
        unit_name=UNIT_ALL,
        unit_content=unit,
        env_name=ENV_ALL,
        env=env_pairs,
        install=install,
        out_dir=out_dir,
    )

    if not install:
        _tell_written(written)
        for p in written:
            target = (
                SYSTEMD_UNIT_DIR if p.name.endswith(".service") else SYSTEMD_ENV_DIR
            )
            print(f"  sudo cp {p} {target}/")
        print("  sudo systemctl daemon-reload")
        if not args.http_host:
            print()
            print_how_to_open(SYSTEMD_ENV_DIR / ENV_ALL)
        return 0

    _make_home(home_dir, _resolve_kt_aio_executable())
    _systemctl("daemon-reload")
    _print_post_install("kohakuterrarium-all.service")
    token = f"{home_dir}/host-token"
    made = "It makes a token at its first start and keeps it in {path}. To read it:"
    print(say(made, path=token))
    print(f"  sudo cat {token}\n")
    _print_who_gets_in("all")
    return 0


def _cmd_uninstall(args: argparse.Namespace) -> int:
    """Disable and remove the requested service role."""
    _require_linux()
    _require_root(args.role)
    service = _service(args.role, args.name)
    unit_file = SYSTEMD_UNIT_DIR / service.unit_file
    home = _home_in(unit_file) or service.home

    _systemctl("disable", "--now", service.unit)
    # Keep what the workers share until no installed one remains.
    others = _other_workers(service) if args.role == "client" else []
    if others:
        print(
            say(
                "Other workers are still installed; the unit file they share stays: "
                "{names}",
                names=", ".join(others),
            ),
            file=sys.stderr,
        )
    else:
        unit_file.unlink(missing_ok=True)
        (SYSTEMD_ENV_DIR / service.env_file).unlink(missing_ok=True)
    if args.role == "client":
        (SYSTEMD_ENV_DIR / f"client.{args.name}.env").unlink(missing_ok=True)
    _remove_when_empty(SYSTEMD_ENV_DIR)

    _systemctl("daemon-reload")

    # State removal is a separate destructive decision from unit removal.
    state_dir = Path(home.replace("%i", args.name))
    if state_dir.exists():
        ask = say(
            "Delete the folder {folder} too, with its saved sessions? [y/N]: ",
            folder=state_dir,
        )
        if input(f"\n{ask}").strip().lower() != "y":
            print(say("Kept: {folder}", folder=state_dir))
        elif left := _remove_state(state_dir, shared="%i" in home):
            failed = "{path} could not be deleted: {reason}"
            print(say(failed, path=state_dir, reason=left), file=sys.stderr)
            return 1
        else:
            print(say("Removed: {folder}", folder=state_dir))
    # A folder elsewhere leaves the empty one that systemd made for its owner.
    beside = Path(service.home.replace("%i", args.name))
    if home != service.home and beside.is_dir() and not any(beside.iterdir()):
        _remove_state(beside, shared="%i" in home)

    print(f"\n{say('Uninstalled: {name}', name=service.unit)}")
    return 0


def _home_in(unit_file: Path) -> str:
    """The folder that an installed unit works in; empty when there is none."""
    try:
        unit = unit_file.read_text(encoding="utf-8")
    except OSError:
        return ""
    line = re.search(r"^WorkingDirectory=(.+)$", unit, re.MULTILINE)
    return line[1] if line else ""


def _other_workers(service: Service) -> list[str]:
    """The further workers that are enabled or that systemd still knows."""
    listed = subprocess.run(
        ["systemctl", "list-units", "--all", "--plain", "--no-legend", service.units],
        capture_output=True,
        text=True,
    )
    known = {line.split()[0] for line in listed.stdout.splitlines() if line.strip()}
    enabled = SYSTEMD_UNIT_DIR.glob(f"*.wants/{service.units}")
    return sorted((known | {link.name for link in enabled}) - {service.unit})


def _remove_state(folder: Path, *, shared: bool) -> str:
    """Remove a state folder and what systemd's link to it points at; returns what failed."""
    real = folder.resolve()
    try:
        shutil.rmtree(real)
        if folder.is_symlink():
            folder.unlink()
    except OSError as exc:
        return str(exc)
    for parent in {folder.parent, real.parent}:
        roots = (Path(STATE_ROOT), Path(STATE_ROOT, "private"))
        if parent not in roots and (shared or roots[0] in parent.parents):
            _remove_when_empty(parent)
    return ""


def _remove_when_empty(folder: Path) -> None:
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def _cmd_status(args: argparse.Namespace) -> int:
    """Show systemd status for the requested service role."""
    _require_linux()
    code = _systemctl("status", _service(args.role, args.name).unit)
    if args.role != "client":
        print(flush=True)
        _print_who_gets_in(args.role)
    return code


def _cmd_edit(args: argparse.Namespace) -> int:
    """Open a systemd override editor for the requested service role."""
    _require_linux()
    _require_root(args.role)
    return _systemctl("edit", _service(args.role, args.name).unit)


def _cmd_join(args: argparse.Namespace) -> int:
    """Have a disconnected worker join again, also one of a unit of the system."""
    base = Path(DEFAULT_HOME_CLIENT_BASE)
    if (SYSTEMD_UNIT_DIR / UNIT_CLIENT_TEMPLATE).exists() and not starts_at_login(None):
        _require_root(args.role)
    return join_cli(args.name, base.glob("*") if base.is_dir() else ())


def _is_of_the_user(args: argparse.Namespace) -> bool:
    """Whether the worker meant is one that starts at the login of this user."""
    entries = login_entries()
    if args.role != "client" or entries is None:
        return False
    if not isinstance(entries, UserUnits):
        return True
    if args.service_command == "install":
        return not args.no_install
    installed = (SYSTEMD_UNIT_DIR / UNIT_CLIENT_TEMPLATE).exists()
    return starts_at_login(args.name) or not installed


def service_cli(args: argparse.Namespace) -> int:
    """Top-level dispatch for ``kt service``."""
    sub = getattr(args, "service_command", None)
    if sub == "join":
        return _cmd_join(args)
    if _is_of_the_user(args):
        return login_service_cli(args)
    args.name = args.name or "worker-1"
    if sub == "install":
        return _cmd_install(args)
    if sub == "uninstall":
        return _cmd_uninstall(args)
    if sub == "status":
        return _cmd_status(args)
    if sub == "edit":
        return _cmd_edit(args)
    usage = "kt service {install|uninstall|status|join|edit}"
    print(say("Usage: {usage}", usage=usage), file=sys.stderr)
    return 2


__all__ = ["service_cli"]
