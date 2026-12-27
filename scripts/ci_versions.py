"""List the tests that only one version of Python failed in a run of the whole matrix.

A push runs one version, so these are what it cannot see. Reads the JUnit files that the
test jobs keep, a folder for each, and writes a table for the page of the run and a line
of JSON for each test. The lists of the last runs, all in one:

    gh run download RUN -n one-python
"""

import argparse
import json
import re
import xml.etree.ElementTree as ElementTree
from collections import defaultdict
from pathlib import Path

JOB = re.compile(r"test-times-(\w+)-latest-(3\.\d+)-\d+-of-\d+")

Cell = tuple[str, str]


def results(folder: Path) -> dict[str, dict[Cell, str]]:
    """What each test ended with, by system and Python: a message, empty when it passed."""
    found: dict[str, dict[Cell, str]] = defaultdict(dict)
    for job in sorted(folder.iterdir()):
        if (names := JOB.fullmatch(job.name)) is None:
            continue
        for file in job.glob("*.xml"):
            for case in ElementTree.parse(file).iter("testcase"):
                bad = [one for one in case if one.tag in ("failure", "error")]
                message = (bad[0].get("message") or bad[0].tag) if bad else ""
                test = f"{case.get('classname')}::{case.get('name')}"
                cells = found[test]
                cell = names[1], names[2]
                cells[cell] = cells.get(cell) or message.partition("\n")[0]
    return found


def one_version(found: dict[str, dict[Cell, str]]) -> list[dict]:
    """The tests that failed with one Python alone and passed with another.

    ``red`` and ``green`` are the systems on which that Python failed and passed it.
    """
    rows = []
    for test, cells in sorted(found.items()):
        versions = {python for (_, python), message in cells.items() if message}
        if len(versions) != 1 or {python for _, python in cells} == versions:
            continue
        (version,) = versions
        own = {
            system: said
            for (system, python), said in cells.items()
            if python == version
        }
        red = sorted(system for system, said in own.items() if said)
        rows.append(
            {
                "test": test,
                "python": version,
                "red": red,
                "green": sorted(set(own) - set(red)),
                "message": own[red[0]][:200],
            }
        )
    return rows


def table(rows: list[dict]) -> str:
    """The rows for the page of the run."""
    if not rows:
        return "No test failed with one version of Python alone.\n"
    lines = ["| Test | Python | Red on | Green on |", "|---|---|---|---|"]
    for row in rows:
        test = row["test"].replace("|", "\\|")
        systems = [", ".join(row[key]) or "-" for key in ("red", "green")]
        lines.append(f"| `{test}` | {row['python']} | {' | '.join(systems)} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="With a folder for each test job.")
    parser.add_argument("--date", required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--to", type=Path, required=True, help="One JSON line a test.")
    args = parser.parse_args()

    rows = one_version(results(args.folder))
    with args.summary.open("a", encoding="utf-8") as page:
        page.write("### Red with one Python alone\n\n" + table(rows))
    lines = "".join(json.dumps({"date": args.date, **row}) + "\n" for row in rows)
    args.to.write_text(lines, encoding="utf-8")
    print(f"{len(rows)} tests failed with one Python alone")


if __name__ == "__main__":
    main()
