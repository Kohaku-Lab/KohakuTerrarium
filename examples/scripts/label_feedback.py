"""Put a label on every line of feedback.csv, which has a column `text`."""

import csv
import json
import shutil
import subprocess
import sys

KT = shutil.which("kt") or "kt"
LABELS = ("bug", "wish", "praise", "other")
TASK = (
    f"Which word fits this feedback best: {', '.join(LABELS)}? Answer with that word."
)


def ask(text: str, tries: int = 2) -> dict | None:
    """What `kt run --json` reports; None when no answer came in time."""
    command = [KT, "run", ".kt/writer", "--no-session", "--json"]
    command += ["--task-timeout", "60", "--task", TASK, "--task-file", "-"]
    for _ in range(tries):
        done = subprocess.run(
            command, input=text, stdout=subprocess.PIPE, encoding="utf-8"
        )
        if done.returncode == 0:
            return json.loads(done.stdout)
        if done.returncode != 124:
            # Standard error has said why, and the next line would fail too.
            sys.exit(done.returncode)
    return None


def main() -> None:
    cost = 0.0
    with (
        open("feedback.csv", encoding="utf-8", newline="") as given,
        open("labels.csv", "w", encoding="utf-8", newline="") as made,
    ):
        table = csv.writer(made)
        table.writerow(["text", "label"])
        for row in csv.DictReader(given):
            report = ask(row["text"])
            word = report["answer"].strip().lower() if report else ""
            table.writerow([row["text"], word if word in LABELS else "?"])
            cost += (report["tokens"]["cost_usd"] or 0) if report else 0
    print(f"{cost:.4f} USD", file=sys.stderr)


if __name__ == "__main__":
    main()
