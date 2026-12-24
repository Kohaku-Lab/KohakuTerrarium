"""``kt shims``: install, show and remove the commands on the terminal."""

import argparse

from kohakuterrarium.cli.installs import kt_commands
from kohakuterrarium.cli.shims import (
    MODE_DEFER_PIPX,
    SHIM_SUBCOMMANDS,
    apply_plan,
    build_plan,
    is_ours,
    shim_path,
)
from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.package_install import package_install


def install_shims() -> int:
    """Install terminal shims for the current runtime."""
    plan = build_plan()
    for line in apply_plan(plan):
        print(line)
    if plan.mode != MODE_DEFER_PIPX and not plan.on_path:
        print()
        print(f"Note: {plan.target_dir} is not on your PATH. Add it, e.g.:")
        if plan.system == "Windows":
            print(
                "  [Environment]::SetEnvironmentVariable('Path', "
                f"[Environment]::GetEnvironmentVariable('Path', 'User') + ';{plan.target_dir}', "
                "'User')"
            )
        else:
            print("  in your shell's startup file (~/.bashrc, ~/.zshrc, ...):")
            print(f'  export PATH="{plan.target_dir}:$PATH"')
    return 0


def shims_status() -> int:
    """Print shim installation and PATH status."""
    plan = build_plan()
    print(f"mode:       {plan.mode}")
    print(
        f"target dir: {plan.target_dir}  ({'on PATH' if plan.on_path else 'NOT on PATH'})"
    )
    if plan.note:
        print(f"note:       {plan.note}")
    for name in SHIM_SUBCOMMANDS:
        dest = shim_path(plan, name)
        state = "installed" if (dest.exists() and is_ours(dest)) else "missing"
        print(f"  {name:<7} {state}  ({dest})")
    return 0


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
                    print(f"removed {dest}")
                    removed += 1
                except OSError as exc:
                    print(f"FAILED to remove {dest}: {exc}")
            else:
                print(f"skip {dest}: not a kohakuterrarium shim")
    if removed == 0:
        print("No shims to remove.")
    return 0


def shims_summary() -> str:
    """One-line status for ``kt doctor`` (never raises)."""
    own = package_install()
    for command in kt_commands() if own else ():
        if command.package == own:
            return f"{command.path} ({own.manager})"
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
        return install_shims()
    if command == "uninstall":
        return shims_uninstall()
    return shims_status()
