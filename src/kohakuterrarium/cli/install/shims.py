"""``kt shims``: install, show and remove the commands on the terminal."""

import argparse
import sys

from kohakuterrarium.cli.install.told import instead_lines
from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import facts
from kohakuterrarium.hosting.installs.follow import (
    follow_this_kt,
    leave_older_runtimes,
)
from kohakuterrarium.hosting.installs.installs import kt_commands
from kohakuterrarium.hosting.installs.new_terminal import new_terminal_path
from kohakuterrarium.hosting.installs.shims import (
    MODE_DEFER_PIPX,
    SHIM_SUBCOMMANDS,
    apply_plan,
    build_plan,
    is_ours,
    shim_path,
)
from kohakuterrarium.hosting.installs.version import detect_install_source
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.utils.platform.user_path import add_to_user_path


def install_shims(add_to_path: bool = False) -> int:
    """Install terminal shims for the current runtime, which then takes the place of
    older ones; 1 when a command still starts one of those."""
    plan = build_plan()
    for line in apply_plan(plan):
        print(line)
    if add_to_path and plan.items:
        add_to_user_path(plan.target_dir)
    elif plan.mode != MODE_DEFER_PIPX and not plan.on_path:
        print()
        missing = "{folder} is not on your PATH. To add it:"
        print(say(missing, folder=plan.target_dir))
        if plan.system == "Windows":
            print(
                "  [Environment]::SetEnvironmentVariable('Path', "
                f"[Environment]::GetEnvironmentVariable('Path', 'User') + ';{plan.target_dir}', "
                "'User')"
            )
        else:
            startup = "in the startup file of your shell (~/.bashrc, ~/.zshrc, ...):"
            print(f"  {say(startup)}")
            print(f'  export PATH="{plan.target_dir}:$PATH"')
    follow_this_kt()
    return 0 if leave_older_runtimes() else 1


def shims_status() -> int:
    """Print shim installation and PATH status."""
    plan = build_plan()
    where = "{folder} (on PATH)" if plan.on_path else "{folder} (NOT on PATH)"
    rows = (
        ("way", plan.mode),
        ("folder", say(where, folder=plan.target_dir)),
        ("note", plan.note),
    )
    print("\n".join(facts(((say(name), value) for name, value in rows), indent="")))
    for name in SHIM_SUBCOMMANDS:
        dest = shim_path(plan, name)
        state = "installed" if (dest.exists() and is_ours(dest)) else "missing"
        print(f"  {name:<7} {say(state)}  ({dest})")
    return 0


def check_first(shell: str = "") -> int:
    """Say on stderr when a new terminal starts another ``kt`` than this one; 3 then."""
    lines = instead_lines(kt_commands(new_terminal_path(shell)))
    for line in lines:
        print(line, file=sys.stderr)
    return 3 if lines else 0


def shims_uninstall() -> int:
    """Remove only shims recognized as owned by KohakuTerrarium."""
    plan = build_plan()
    removed = 0
    for name in SHIM_SUBCOMMANDS:
        dest = shim_path(plan, name)
        if dest.exists() or dest.is_symlink():
            if is_ours(dest):
                try:
                    dest.unlink()
                    print(say("removed {path}", path=dest))
                    removed += 1
                except OSError as exc:
                    failed = "{path} could not be deleted: {reason}"
                    print(say(failed, path=dest, reason=exc))
            else:
                print(say("{path} stays: it is not a command of KT", path=dest))
    if removed == 0:
        print(say("There is nothing to remove."))
    return 0


def shims_summary() -> str:
    """One-line status for ``kt doctor`` (never raises)."""
    own = package_install()
    for command in kt_commands() if own else ():
        if command.package == own:
            return f"{command.path} ({own.called or detect_install_source()})"
    try:
        plan = build_plan()
    except Exception as exc:  # pragma: no cover - defensive
        return say("unavailable ({reason})", reason=exc)
    installed = [
        name
        for name in SHIM_SUBCOMMANDS
        if (lambda d: d.exists() and is_ours(d))(shim_path(plan, name))
    ]
    if not installed:
        return say("not installed (run `kt shims install`)")
    where = "on PATH" if plan.on_path else "NOT on PATH"
    return say(
        f"{{names}} -> {{folder}} ({where})",
        names=", ".join(installed),
        folder=plan.target_dir,
    )


def shims_cli(args: argparse.Namespace) -> int:
    """Dispatch shim management commands."""
    command = getattr(args, "shims_command", None)
    if command == "install":
        return install_shims(getattr(args, "add_to_path", False))
    if command == "uninstall":
        return shims_uninstall()
    if command == "check":
        return check_first(args.shell)
    return shims_status()
