"""Try every check, whatever became of the one before, and write down all of them."""

import asyncio
import json
import os
import subprocess
import sys
import time
import traceback
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any


def only_on_a_runner() -> None:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("This changes the Mac it runs on; it is for a runner of GitHub alone.")


def is_in_front() -> bool:
    """Whether the desktop of this account is the one on the monitor."""
    return os.stat("/dev/console").st_uid == os.getuid()


class Report:
    """The checks of one run, in ``folder/report.json`` after each of them."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.checks: list[dict[str, Any]] = []
        self.facts: dict[str, Any] = {}

    async def check(
        self, name: str, does: Callable[[], Awaitable[Any]], after=None, limit=300.0
    ) -> Any:
        """Do one check within ``limit`` seconds; what it returns is written down."""
        began, said, fault = time.monotonic(), None, ""
        try:
            said = await asyncio.wait_for(does(), limit)
        except Exception:
            fault = traceback.format_exc()
        number = len(self.checks) + 1
        self.checks.append(
            {
                "name": name,
                "ok": not fault,
                "seconds": round(time.monotonic() - began, 2),
                "said": said,
                "fault": fault,
            }
        )
        print(f"{'ok  ' if not fault else 'FAIL'} {number:02} {name}", flush=True)
        if said is not None or fault:
            print(f"     {fault or said}", flush=True)
        try:
            if after is not None:
                await asyncio.wait_for(
                    after(f"{number:02}-{name.replace(' ', '-')}"), 120
                )
        except Exception:
            traceback.print_exc()
        self.write()
        return said

    def write(self) -> None:
        said = {"facts": self.facts, "checks": self.checks}
        text = json.dumps(said, indent=2, ensure_ascii=False, default=str)
        (self.folder / "report.json").write_text(text, encoding="utf-8")
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            rows = [
                f"| {'ok' if one['ok'] else '**failed**'} | {one['name']} "
                f"| {one['seconds']} |"
                for one in self.checks
            ]
            head = [f"### {self.folder.name}", "", "| | check | s |", "|-|-|-|"]
            Path(summary).write_text("\n".join([*head, *rows, ""]), encoding="utf-8")

    @property
    def failed(self) -> int:
        return sum(not one["ok"] for one in self.checks)


def photograph(target: Path) -> None:
    """A picture of the whole monitor."""
    subprocess.run(["/usr/sbin/screencapture", "-x", str(target)], timeout=30)
