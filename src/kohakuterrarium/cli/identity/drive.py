"""``kt config drive`` — operator CLI over the Studio Drive settings façade.

Thin terminal wrapper around :mod:`kohakuterrarium.studio.identity.drive_settings.settings`:
``show`` / ``set`` / ``registrations`` manage the canonical
``drive-settings.yaml``; ``apply`` validates that the saved settings resolve. A
raw save is deliberately distinct from live apply — the CLI has no running engine
to swap, so ``apply`` reports validity + ``restart_required`` rather than claiming
a live runtime changed.
"""

from typing import Any

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import cells, facts
from kohakuterrarium.studio.identity.drive_settings import settings as ds
from kohakuterrarium.terrarium.drive.errors import DriveError
from kohakuterrarium.utils.config_dir import to_run


def show_cli() -> int:
    """Print the runtime + per-registration enabled state from the settings file."""
    status = ds.settings_status()
    if status.get("parse_error"):
        _tell_unusable(status["parse_error"])
        return 1
    runtime = status.get("runtime") or {}
    rows = (
        (say("file"), ds.drive_settings_path()),
        (say("revision"), status.get("settings_revision")),
    )
    print("\n".join(facts(rows, indent="")))
    print(f"runtime.enabled: {runtime.get('enabled', False)}")
    for key in (
        "max_active_per_creature",
        "max_pending_per_graph",
        "max_consecutive_drive_turns",
        "dispatcher_concurrency",
    ):
        if key in runtime:
            print(f"runtime.{key}: {runtime[key]}")
    _print_registrations(status.get("registrations") or [])
    return 0


def registrations_cli() -> int:
    """List available Drive registrations and their enabled/load state."""
    status = ds.settings_status()
    if status.get("parse_error"):
        _tell_unusable(status["parse_error"])
        return 1
    regs = status.get("registrations") or []
    if not regs:
        print(say("There is no kind of Drive here."))
        return 0
    _print_registrations(regs)
    return 0


def set_cli(field: str | None, value: str | None) -> int:
    """Set a runtime field or toggle a registration, then save (CAS-checked).

    ``field`` is either ``registration:<name>`` (value on/off) or a
    ``runtime.<name>`` / bare runtime field name, ``retry.<name>`` included
    (value coerced to bool/int/float).
    """
    if not field or value is None:
        print(say("Usage: {usage}", usage="kt config drive set <field> <value>"))
        print(say("For example:"))
        print("  kt config drive set enabled true")
        print("  kt config drive set max_active_per_creature 8")
        print("  kt config drive set registration:generic on")
        return 2
    try:
        settings = ds.load_settings()
    except DriveError as exc:
        _tell_unusable(reason(exc))
        return 1
    data = ds.settings_to_dict(settings)
    try:
        _apply_set(data, field, value)
        saved = ds.save_settings(
            data,
            expected_revision=settings.revision,
            expected_exists=settings.revision is not None,
        )
    except DriveError as exc:
        _tell_wrong(exc)
        return 1
    done = (
        "Saved (revision {number}). A running server takes it when it starts again. To "
        "check it: {command}"
    )
    check = to_run("kt config drive apply")
    print(say(done, number=saved.settings.revision, command=check))
    if saved.durability is ds.SaveDurability.FILE_ONLY:
        print(
            say(
                "This disk could not confirm that the file is written. It may be lost "
                "if the power fails now."
            )
        )
    return 0


def apply_cli() -> int:
    """Validate that the saved settings resolve; report live-apply expectation.

    The CLI owns no running engine, so a successful resolve is reported as
    ``restart_required`` for any running server, also when they switch the runtime
    off; the file takes effect on the next engine start.
    """
    try:
        spec = ds.resolve_runtime()
    except DriveError as exc:
        _tell_wrong(exc)
        return 1
    if not spec.config.enabled:
        print(
            say(
                "The settings are right, and Drives are off. A running server ends them "
                "when it starts again."
            )
        )
        return 0
    names = sorted(r.name for r in spec.registrations) if spec.registrations else []
    print(
        say("The settings are right. A running server takes them when it starts again.")
    )
    if names:
        print(say("on: {names}", names=", ".join(names)))
    return 0


def _tell_unusable(why: str) -> None:
    file = ds.drive_settings_path()
    print(say("{file} cannot be used: {reason}", file=file, reason=why))


def _tell_wrong(error: DriveError) -> None:
    print(say("The settings are not right: {reason}", reason=reason(error)))


def _apply_set(data: dict[str, Any], field: str, value: str) -> None:
    """Apply one CLI field assignment to the settings mapping."""
    if field.startswith("registration:"):
        name = field.split(":", 1)[1]
        if not name:
            raise DriveError(say("A name is required."))
        enabled = _coerce_bool(value)
        regs = data.setdefault("registrations", {})
        entry = regs.get(name) or {}
        entry["enabled"] = enabled
        entry.setdefault("options", {})
        regs[name] = entry
        return
    key = field.split(".", 1)[1] if field.startswith("runtime.") else field
    runtime = data.setdefault("runtime", {})
    group, dot, name = key.partition(".")
    into = runtime.get(group) if dot else runtime
    name = name if dot else key
    if not isinstance(into, dict) or isinstance(into.get(name, {}), dict):
        unknown = "There is no field '{name}'. There are: {names}"
        raise DriveError(say(unknown, name=field, names=_known_fields(runtime)))
    into[name] = _coerce_scalar(value)


def _known_fields(runtime: dict[str, Any]) -> str:
    """The names ``set`` takes, those of a group with the group before them."""
    names: list[str] = []
    for key, value in runtime.items():
        names += [f"{key}.{one}" for one in value] if isinstance(value, dict) else [key]
    return ", ".join([*names, "registration:<name>"])


def _coerce_bool(value: str) -> bool:
    """Parse accepted CLI boolean spellings."""
    lowered = value.strip().lower()
    if lowered in ("true", "on", "1", "yes"):
        return True
    if lowered in ("false", "off", "0", "no"):
        return False
    raise DriveError(say("This takes on or off, not '{value}'.", value=value))


def _coerce_scalar(value: str) -> Any:
    """Coerce a CLI value to a boolean or a number when possible."""
    lowered = value.strip().lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    for number in (int, float):
        try:
            return number(value)
        except ValueError:
            continue
    return value


def _print_registrations(regs: list[dict[str, Any]]) -> None:
    """Print registration status rows."""
    if not regs:
        return
    print(say("Kinds of Drives:"))
    names = max(len(reg.get("name", "?")) for reg in regs)
    states = {on: say("on" if on else "off") for on in (True, False)}
    wide = max(map(cells, states.values()))
    for reg in regs:
        state = states[bool(reg.get("enabled"))]
        state += " " * (wide - cells(state))
        load = reg.get("load_status") or (
            "available" if reg.get("available") else "installed"
        )
        shown = say({"available": "usable"}.get(load, load))
        print(f"  [{state}] {reg.get('name', '?'):<{names}}  {shown}")


__all__ = [
    "apply_cli",
    "registrations_cli",
    "set_cli",
    "show_cli",
]
