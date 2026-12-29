"""Run tests as a slow computer would, to find those that count on a fast one.

    python scripts/slow_tests/run.py OUT --rate 40 tests/unit tests/integration
    python scripts/slow_tests/run.py OUT --delays 1 tests/unit tests/integration

``--rate`` gives each part two cores and that percentage of their time (Windows);
``--delays`` lets work wait where it crosses a thread or a process, the same way each
time for one seed. OUT is a new folder: a log and a report of each part, and ``red.txt``.
"""

import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))

import ci_parts  # noqa: E402

if sys.platform == "win32":
    from win_job import run_in_job

# How many times as long as usual a test may take here.
LONGER = "5"


def _asked() -> argparse.Namespace:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("out", type=Path)
    ask.add_argument("tests", nargs="+", help="folders, files or single tests")
    ask.add_argument("--parts", type=int, default=6, help="so many run side by side")
    ask.add_argument("--workers", type=int, default=4, help="of each part")
    ask.add_argument("--cores", type=int, default=2, help="of each part")
    ask.add_argument("--first", type=int, default=0, help="the first core to use")
    ask.add_argument("--group", type=int, default=0, help="its processor group")
    ask.add_argument("--rate", type=int, default=0, help="percent of those cores")
    ask.add_argument("--delays", default="", help="a seed")
    ask.add_argument("--repeat", type=int, default=0, help="each time another seed")
    return ask.parse_args()


def _parts(asked: argparse.Namespace) -> list[list[str]]:
    folders = [Path(one) for one in asked.tests if Path(one).is_dir()]
    single = [one for one in asked.tests if not Path(one).is_dir()]
    if asked.repeat:
        return [asked.tests] * asked.repeat
    split = ci_parts.split(ci_parts.files_of(folders, []), asked.parts)
    parts = [[str(file) for file in part] for part in split] or [[]]
    for number, one in enumerate(single):
        parts[number % len(parts)].append(one)
    return [part for part in parts if part]


def _surroundings(asked: argparse.Namespace, number: int) -> dict[str, str]:
    secret = ("_API_KEY", "_TOKEN")
    env = {k: v for k, v in os.environ.items() if not k.upper().endswith(secret)}
    paths = [str(HERE / "plug"), str(ROOT / "src"), env.get("PYTHONPATH", "")]
    seed = f"{asked.delays}.{number}" if asked.delays and asked.repeat else asked.delays
    return env | {
        "PYTHONUTF8": "1",
        "PYTHONPATH": os.pathsep.join(filter(None, paths)),
        "KT_SLOW_LIMITS": LONGER,
        "KT_SLOW_REDS": str(asked.out / "red.txt"),
        "KT_SLOW_DELAYS": seed,
    }


def _run(asked: argparse.Namespace, number: int, part: list[str]) -> None:
    listed = asked.out / f"{number}.txt"
    listed.write_text("\n".join(part), "utf-8")
    words = [sys.executable, "-m", "pytest", f"@{listed}", "-q", "--tb=short"]
    words += ["-n", str(asked.workers), "-p", "kt_slow", "-p", "no:cacheprovider"]
    words += [f"--basetemp={asked.out / f'temp{number}'}"]
    words += [f"--junitxml={asked.out / f'{number}.xml'}"]
    began = time.monotonic()
    with open(asked.out / f"{number}.log", "w", encoding="utf-8") as log:
        given = {"env": _surroundings(asked, number), "cwd": ROOT, "stdout": log}
        given |= {"stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
        if sys.platform == "win32":
            first = asked.first + asked.cores * (number - 1)
            code = run_in_job(words, asked, first, **given)
        else:
            code = subprocess.run(words, **given).returncode
    print(f"part {number}: exit {code} after {time.monotonic() - began:.0f} s")


def main() -> int:
    asked = _asked()
    if asked.rate and sys.platform != "win32":
        sys.exit("--rate needs Windows; --delays works everywhere")
    asked.out = asked.out.resolve()
    asked.out.mkdir(parents=True)
    os.chdir(ROOT)
    numbered = enumerate(_parts(asked), 1)
    parts = [threading.Thread(target=_run, args=(asked, *one)) for one in numbered]
    for part in parts:
        part.start()
    for part in parts:
        part.join()
    red = asked.out / "red.txt"
    lines = red.read_text("utf-8").splitlines() if red.exists() else []
    names = [line for line in lines if line.startswith("##### ")]
    print(*names, f"{len(names)} red", sep="\n")
    return bool(names)


if __name__ == "__main__":
    sys.exit(main())
