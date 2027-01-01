"""KT with a scripted model and some conversations: serve.py PORT FOLDER

The tests and the source are those of PYTHONPATH. It writes the id of a conversation to
FOLDER/session and ends when FOLDER/stop is there.
"""

import sys
import time
from pathlib import Path

from tests.e2e._kt import Kt

LINES = "\n\n".join(
    f"{n}. The jar with number {n} stands in the sun." for n in range(40)
)


def main(port: int, folder: Path) -> None:
    kt = Kt(folder / "home", [{"response": LINES}] * 9)
    creature = folder / "writer"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: writer\nsystem_prompt: You write.\n")
    with kt.serve(port=port) as server:
        server.post("/api/setup/approvals", {"choice": "free"})
        for name in ("Jars", "Moss", "Tea"):
            work = folder / name
            work.mkdir()
            made = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(creature), "pwd": str(work), "name": name},
            )
            session, one = made["session_id"], made["creatures"][0]["creature_id"]
            server.post(
                f"/api/sessions/{session}/creatures/{one}/input",
                {"content": "Count the jars", "event_id": f"{one}-1"},
            )
        (folder / "session").write_text(session)
        while not (folder / "stop").exists():
            time.sleep(0.5)


main(int(sys.argv[1]), Path(sys.argv[2]))
