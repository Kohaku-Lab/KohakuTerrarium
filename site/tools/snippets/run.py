"""Runs the code on the front page and compares what it prints with the page.

    python tools/snippets/run.py [--write] [--biome <folder>]

Needs KohakuTerrarium with its `dev` extra and kt-biome. The code runs in a temporary
folder and home with a scripted model, so it needs no key and leaves nothing behind.
`--write` puts the result into `src/data/printed.json`.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from kohakuterrarium.packages import resolve_package_path

SITE = Path(__file__).parents[2]
SNIPPETS = SITE / "src" / "snippets"
PRINTED = SITE / "src" / "data" / "printed.json"
KEPT = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "COMSPEC", "PATHEXT", "WINDIR")


def prepare(work: Path, biome: Path) -> dict[str, str]:
    """Fills the folder the code runs in, and returns its environment."""
    home = work / "home"
    (home / "packages").mkdir(parents=True)
    (home / "packages" / "kt-biome.link").write_text(str(biome), encoding="utf-8")
    (work / "model.json").write_text('{"script": ["-"]}', encoding="utf-8")
    shutil.copytree(SNIPPETS / "creatures", work / "creatures")
    env = {key: os.environ[key] for key in KEPT if key in os.environ}
    return env | {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "KT_CONFIG_DIR": str(home),
        "KT_TEST_LLM_SCRIPT": str(work / "model.json"),
        "PYTHONUTF8": "1",
    }


def run(work: Path, env: dict[str, str]) -> str:
    out = work / "ask.out"
    one = Path(__file__).with_name("one.py")
    done = subprocess.run(
        [sys.executable, str(one), str(SNIPPETS / "ask.py"), str(out)],
        cwd=work,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    if done.returncode:
        raise SystemExit(f"ask.py does not run\n{done.stderr[-2000:]}")
    return out.read_text(encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--biome", type=Path)
    options = parser.parse_args()
    biome = (options.biome or resolve_package_path("@kt-biome")).resolve()
    with tempfile.TemporaryDirectory(
        prefix="kt-snippets-", ignore_cleanup_errors=True
    ) as folder:
        work = Path(folder)
        printed = run(work, prepare(work, biome))
    if options.write:
        page = {"day": date.today().isoformat(), "ask": printed}
        text = json.dumps(page, ensure_ascii=False, indent=2) + "\n"
        PRINTED.write_text(text, encoding="utf-8", newline="\n")
    shown = json.loads(PRINTED.read_text(encoding="utf-8"))["ask"]
    if printed != shown:
        print(f"ask.py prints {printed!r}, the page shows {shown!r}")
        return 1
    print("ask.py prints what the page shows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
