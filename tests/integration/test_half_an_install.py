"""An update of KT's libraries broke off: every command says what is wrong and the one
command that repairs it, in the language of the user, and never a traceback."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"


def _break_off(site: Path) -> None:
    """httpx as an update leaves it that ended in the middle: some of its files are there."""
    info = site / "httpx-0.28.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Name: httpx\nVersion: 0.28.0\n")
    (info / "RECORD").write_text("httpx/__init__.py,,\nhttpx/_client.py,,10\n")
    (site / "httpx").mkdir()
    (site / "httpx" / "__init__.py").write_text("from httpx._client import Client\n")
    own = site / "kohakuterrarium-9.0.dist-info"
    own.mkdir()
    needs = "Requires-Dist: httpx>=0.27\nRequires-Dist: openai>=900\n"
    (own / "METADATA").write_text(f"Name: kohakuterrarium\nVersion: 9.0\n{needs}")
    (own / "RECORD").write_text("")


@pytest.mark.parametrize(
    "start",
    [
        ["-m", "kohakuterrarium", "doctor"],
        ["-m", "kohakuterrarium.doors", "doctor"],
        ["-m", "kohakuterrarium", "serve", "start", "--foreground", "--port", "0"],
    ],
    ids=["kt", "launcher", "server"],
)
def test_a_command_of_half_an_install(tmp_path, start):
    site = tmp_path / "site"
    _break_off(site)
    env = {
        **os.environ,
        "LC_ALL": "zh_TW.UTF-8",
        "KT_CONFIG_DIR": str(tmp_path / "home"),
        "PYTHONPATH": os.pathsep.join([str(site), str(SRC)]),
    }
    done = subprocess.run(
        [sys.executable, *start],
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )
    said = done.stdout + done.stderr
    assert done.returncode == 1, said
    assert "Traceback" not in said
    assert "缺少 httpx" in said or "httpx 的檔案" in said
    assert "openai" in said and ">=900" in said
    repair = said.strip().splitlines()[-1]
    assert "install" in repair and "kohakuterrarium" in repair
    log = "".join(
        path.read_text(encoding="utf-8")
        for path in (tmp_path / "home" / "logs").rglob("*")
        if path.is_file()
    )
    assert "Traceback" in log
