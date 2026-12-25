"""The last part of ``kt doctor``: what this KohakuTerrarium leaves open."""

from typing import Any

import httpx

from kohakuterrarium.api.auth.config import load_auth_config, unread_settings
from kohakuterrarium.cli.words import WORDS, say, told
from kohakuterrarium.studio.audit.finding import OTHERS, unread_findings
from kohakuterrarium.studio.audit.machine import machine_findings
from kohakuterrarium.utils.network.host_api import ports

ANSWER_SECONDS = 15.0


def open_things_lines() -> list[str]:
    """The findings of every running server here, else those of this machine alone."""
    findings: list[dict[str, Any]] = []
    notes = []
    unknown = False
    for port in ports():
        answer = _ask_server(port)
        if answer is None:
            unread = (
                "The KohakuTerrarium at port {port} did not say what it leaves open: "
                "look in its Settings, under Security check."
            )
            notes.append(say(unread, port=port))
            unknown = True
            continue
        findings += [found for found in answer["findings"] if found not in findings]
        notes += [
            say("No answer from the machine {name}.", name=name)
            for name in answer["silent"]
        ]
    if not findings:
        findings = [{**f.as_dict(), "node": ""} for f in machine_findings()]
    here = [{**f.as_dict(), "node": ""} for f in unread_findings(unread_settings())]
    findings += [found for found in here if found not in findings]
    if findings:
        lines = [say("What is open: {count}", count=len(findings))]
    else:
        nothing = "What is open: not known" if unknown else "What is open: nothing"
        lines = [say(nothing)]
    for finding in sorted(findings, key=lambda found: found["level"] != OTHERS):
        lines += _finding_lines(finding)
    return [*lines, *(f" ? {note}" for note in notes)]


def _finding_lines(finding: dict[str, Any]) -> list[str]:
    mark = "!" if finding["level"] == OTHERS else "·"
    where = f" ({finding['node']})" if finding["node"] else ""
    title, meaning = (told(finding[part], WORDS, say) for part in ("title", "meaning"))
    lines = [f" {mark} {title}{where}", f"     {meaning}"]
    for item in finding["items"]:
        detail = f": {item['detail']}" if item.get("detail") else ""
        lines.append(f"     - {item['label']}{detail}")
    return lines


def _ask_server(port: int) -> dict[str, Any] | None:
    config = load_auth_config()
    headers = {}
    if config.host_token:
        headers["Authorization"] = f"Bearer {config.host_token}"
    if config.admin_token:
        headers["X-Admin-Token"] = config.admin_token
    try:
        answer = httpx.get(
            f"http://127.0.0.1:{port}/api/audit",
            headers=headers,
            timeout=ANSWER_SECONDS,
            trust_env=False,
        )
        answer.raise_for_status()
        found = answer.json()
    except (httpx.HTTPError, ValueError):
        return None
    return found if isinstance(found, dict) and "findings" in found else None


__all__ = ["open_things_lines"]
