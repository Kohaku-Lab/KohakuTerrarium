"""Runs every snippet of the build page and compares what it prints with the page.

    python tools/snippets/run.py [--write] [--biome <folder>]

Needs KohakuTerrarium with its `dev` extra, kt-biome and Node. Each snippet runs in
a temporary folder and home with a scripted model, so it needs no key and leaves
nothing behind. `--write` puts the results into `src/data/printed.json`.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import httpx

from kohakuterrarium.packages import resolve_package_path

SITE = Path(__file__).parents[2]
SNIPPETS = SITE / "src" / "snippets"
PRINTED = SITE / "src" / "data" / "printed.json"
IN_PYTHON = ["ask", "watch", "tool", "plugin", "two", "chain", "later", "service"]
IN_PYTHON += ["mcp", "anatomy"]
KEPT = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "COMSPEC", "PATHEXT", "WINDIR")
JOB_ID = re.compile(r"\[[0-9a-f]{6}\]")


def prepare(work: Path, biome: Path) -> dict[str, str]:
    """Fills the folder the snippets run in, and returns their environment."""
    home = work / "home"
    (home / "packages").mkdir(parents=True)
    copy = work / "kt-biome"
    leave = shutil.ignore_patterns(".git", "tests", "__pycache__")
    shutil.copytree(biome, copy, ignore=leave)
    # The scripted model writes its tool calls as text, so this copy asks for them that way.
    general = copy / "creatures" / "general" / "config.yaml"
    text = general.read_text(encoding="utf-8")
    text = text.replace("controller:\n", "controller:\n  tool_format: bracket\n", 1)
    general.write_text(text, encoding="utf-8")
    (home / "packages" / "kt-biome.link").write_text(str(copy), encoding="utf-8")
    (work / "model.json").write_text(
        '{"script": ["Ferns and moss."]}', encoding="utf-8"
    )
    note = "Ferns: damp soil. Never a south window.\n"
    (work / "notes.md").write_text(note, encoding="utf-8")
    shutil.copytree(SNIPPETS / "creatures", work / "creatures")
    shutil.copy(SNIPPETS / "creatures" / "stock_server.py", work)
    env = {key: os.environ[key] for key in KEPT if key in os.environ}
    env["PATH"] = os.pathsep.join([str(Path(sys.executable).parent), env["PATH"]])
    return env | {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "KT_CONFIG_DIR": str(home),
        "KT_TEST_LLM_SCRIPT": str(work / "model.json"),
        "PYTHONUTF8": "1",
    }


def run(command: list[str], work: Path, env: dict[str, str]) -> str:
    done = subprocess.run(
        command,
        cwd=work,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    if done.returncode:
        raise RuntimeError(done.stderr[-2000:])
    return done.stdout


def in_python(name: str, work: Path, env: dict[str, str]) -> str:
    out = work / f"{name}.out"
    one = Path(__file__).with_name("one.py")
    run([sys.executable, str(one), name, str(out)], work, env)
    return out.read_text(encoding="utf-8")


def over_http(work: Path, env: dict[str, str]) -> str:
    """The JavaScript snippet, against a server of its own."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    address = f"127.0.0.1:{port}"
    command = [sys.executable, "-m", "kohakuterrarium.api.main"]
    command += ["--host", "127.0.0.1", "--port", str(port)]
    with open(work / "server.log", "w", encoding="utf-8") as log:
        server = subprocess.Popen(
            command, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log
        )
        try:
            until = time.monotonic() + 60
            while True:
                try:
                    httpx.get(f"http://{address}/api/health", trust_env=False)
                    break
                except httpx.TransportError:
                    if server.poll() is not None or time.monotonic() > until:
                        raise
                    time.sleep(0.25)
            text = (SNIPPETS / "http.mjs").read_text(encoding="utf-8")
            assert "localhost:8001" in text
            script = work / "ask.mjs"
            script.write_text(text.replace("localhost:8001", address), encoding="utf-8")
            return run(["node", str(script)], work, env)
        finally:
            server.terminate()
            server.wait(20)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--biome", type=Path)
    options = parser.parse_args()
    biome = options.biome or resolve_package_path("@kt-biome")
    printed, failed = {}, []
    with tempfile.TemporaryDirectory(
        prefix="kt-snippets-", ignore_cleanup_errors=True
    ) as folder:
        work = Path(folder)
        env = prepare(work, biome)
        for name in [*IN_PYTHON, "http"]:
            try:
                if name == "http":
                    printed[name] = over_http(work, env)
                else:
                    printed[name] = in_python(name, work, env)
            except (RuntimeError, subprocess.TimeoutExpired, httpx.HTTPError) as error:
                failed.append(f"{name}: does not run\n{error}")
    printed.pop("anatomy", None)
    if options.write and not failed:
        page = {"day": date.today().isoformat(), "jobs": printed}
        PRINTED.write_text(
            json.dumps(page, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    shown = json.loads(PRINTED.read_text(encoding="utf-8"))["jobs"]
    for name, text in printed.items():
        if JOB_ID.sub("", text) != JOB_ID.sub("", shown.get(name, "")):
            failed.append(
                f"{name}: prints {text!r}, the page shows {shown.get(name)!r}"
            )
    print("\n\n".join(failed) or f"{len(printed)} snippets print what the page shows")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
