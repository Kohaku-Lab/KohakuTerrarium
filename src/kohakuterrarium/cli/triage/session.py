"""Create a triage session directory with ``context.md`` and the playbook prompt."""

import json
import platform
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import (
    OWN_SESSIONS,
    config_dir,
    saved_sessions_dir,
    server_run_dir,
)
from kohakuterrarium.utils.logging import log_dir
from kohakuterrarium.cli.triage.playbook import (
    TRIAGE_PROMPT_FILE_NAME,
    TriageContext,
    TriagePaths,
    build_triage_context,
    build_triage_seed_prompt,
)
from kohakuterrarium.hosting.installs.version import (
    detect_install_source,
    get_git_info,
    get_package_version,
)
from kohakuterrarium.utils.network.host_api import ports as announced_ports
from kohakuterrarium.utils.process.identity import Match, is_running, match

SECRET_NAMES = (
    "api_keys.yaml",
    "codex-auth.json",
    "auth.db",
    "config.toml",
    "host-token",
    OWN_SESSIONS,
    "push",
    "users",
)


@dataclass(frozen=True)
class TriageSession:
    """Paths created for one ``kt triage`` invocation."""

    session_dir: Path
    context_file_path: Path
    prompt_file_path: Path


def triage_source_cache_dir(home: Path) -> Path:
    """Directory where the triage playbook caches version-matched source clones."""
    return home / "triage" / "source"


def _read_server_state(path: Path) -> dict[str, Any]:
    """Read ``web.json`` safely; return an empty dict if missing or malformed."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _read_pid(path: Path) -> int | None:
    """Read an integer PID from ``web.pid`` if present and valid."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def _parse_iso(raw: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp string if valid, else return ``None``."""
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def describe_server_process(run_dir: Path | None = None) -> str:
    """Describe whether a local KT server is running based on state files and ports."""
    folder = run_dir if run_dir is not None else server_run_dir()
    state_file = folder / "web.json"
    pid_file = folder / "web.pid"
    state = _read_server_state(state_file)
    pid = state.get("pid") if isinstance(state.get("pid"), int) else _read_pid(pid_file)

    if pid is not None:
        recorded = state.get("process")
        recorded_str = recorded if isinstance(recorded, str) and recorded else None
        started_at = _parse_iso(state.get("started_at"))
        if recorded_str is not None or started_at is not None:
            found = match(pid, recorded_str, started_at)
        else:
            found = Match.SAME if is_running(pid) else Match.GONE
        version = state.get("version")
        version_text = f"version {version}" if version else "version not recorded"
        url = state.get("url") or ""
        detail = ", ".join(part for part in (url, version_text) if part)
        if found is Match.SAME:
            return f"running (pid {pid}, {detail})"
        if found is Match.UNKNOWN:
            return f"unknown (pid {pid} exists but identity could not be verified; {detail})"
        return f"not running (state file is stale: pid {pid} is dead; last {detail})"

    live_ports = announced_ports()
    if live_ports:
        joined = ", ".join(str(port) for port in live_ports)
        return f"running (announced local API port(s): {joined}; no web.json)"
    return f"not running (no web.pid or web.json in {folder})"


def _format_git_summary(info: dict[str, str | bool]) -> str:
    """Summarize a local git checkout when running from source, else empty."""
    if not info.get("available"):
        return ""
    branch = str(info.get("branch") or "")
    summary = str(info.get("summary") or "")
    if branch and summary:
        return f"{branch} @ {summary}"
    return summary or branch


def _timestamp_folder_name(now: datetime) -> str:
    """Format an ISO-8601 UTC timestamp safe for folder names on all platforms."""
    iso = now.astimezone(timezone.utc).isoformat(timespec="milliseconds")
    return iso.replace("+00:00", "Z").replace(":", "-").replace(".", "-")


def write_triage_session(
    home: Path | None = None,
    *,
    launched_as: str = "kt triage",
    now: datetime | None = None,
) -> TriageSession:
    """Write ``context.md`` and ``triage-playbook.md`` into a fresh triage folder."""
    resolved_home = home.resolve() if home is not None else config_dir()
    resolved_home.mkdir(parents=True, exist_ok=True)
    run_dir = server_run_dir() if home is None else resolved_home / "run"
    logs_dir = log_dir() if home is None else resolved_home / "logs"
    sessions_dir = saved_sessions_dir() if home is None else resolved_home / "sessions"

    stamp = now if now is not None else datetime.now(timezone.utc)
    session_dir = resolved_home / "triage" / _timestamp_folder_name(stamp)
    session_dir.mkdir(parents=True, exist_ok=True)

    paths = TriagePaths(
        config_dir=resolved_home,
        logs_dir=logs_dir,
        server_run_dir=run_dir,
        server_log=run_dir / "web.log",
        server_pid=run_dir / "web.pid",
        server_state=run_dir / "web.json",
        desktop_log=resolved_home / "app.log",
        runtime_dir=resolved_home / "runtime",
        sessions_dir=sessions_dir,
        packages_dir=resolved_home / "packages",
        source_cache_dir=triage_source_cache_dir(resolved_home),
        secret_paths=tuple(resolved_home / name for name in SECRET_NAMES),
    )

    context = TriageContext(
        generated_at=stamp.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        cli_version=get_package_version(),
        install_source=detect_install_source(),
        git_summary=_format_git_summary(get_git_info()),
        launched_as=launched_as,
        os_info=f"{platform.system()} {platform.release()} ({platform.machine()})",
        python_version=f"{platform.python_version()} ({platform.python_implementation()})",
        server=describe_server_process(run_dir),
        paths=paths,
    )

    context_file_path = session_dir / "context.md"
    context_file_path.write_text(build_triage_context(context), encoding="utf-8")

    prompt_file_path = session_dir / TRIAGE_PROMPT_FILE_NAME
    prompt_file_path.write_text(
        build_triage_seed_prompt(context_file_path), encoding="utf-8"
    )

    return TriageSession(
        session_dir=session_dir,
        context_file_path=context_file_path,
        prompt_file_path=prompt_file_path,
    )


__all__ = [
    "SECRET_NAMES",
    "TriageSession",
    "describe_server_process",
    "triage_source_cache_dir",
    "write_triage_session",
]
