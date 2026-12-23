"""E2E journey: two machines keep working while their host is killed, twice.

A host and two workers are real ``kt`` processes with homes of their own; the
only seam is the model (``KT_TEST_LLM_SCRIPT``). A writer on one machine sends
pages to an editor on the other. The host is ended at once in the middle of it,
and later once more while a message of the user waits for a machine that is off.
Every page and every message arrives exactly once, in the order it was sent.
"""

import re

import pytest

from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

PAGES = 8
TOKEN = "for-this-test"


def _send(page: int) -> dict:
    call = (
        "[/send_channel]\n@@channel=team\n"
        f"@@message=page {page} of the draft\n[send_channel/]"
    )
    # Slow enough that the pages take some seconds.
    return {"response": call, "delay_per_chunk": 0.05}


def _creature(kt: Kt, name: str) -> str:
    folder = kt.home / name
    folder.mkdir()
    (folder / "config.yaml").write_text(
        f"name: {name}\nsystem_prompt: You help.\ntool_format: bracket\n",
        encoding="utf-8",
    )
    return str(folder)


def test_messages_arrive_once_over_a_killed_host(tmp_path):
    host = Kt(tmp_path / "host", ["OK"])
    desk = Kt(
        tmp_path / "desk", [*map(_send, range(1, PAGES + 1)), "All pages are sent."]
    )
    laptop = Kt(tmp_path / "laptop", ["Noted."] * 40)
    door = f"127.0.0.1:{free_port()}"
    # ``--dev``: a server without the page, which nobody opens here.
    options = ("--dev", "--mode", "lab-host", "--lab-bind", door, "--lab-token", TOKEN)

    def join(kt: Kt, name: str):
        address = ("--host", f"ws://{door}", "--token", TOKEN)
        return kt.start("lab-client", *address, "--name", name)

    def connected(*names: str) -> None:
        def here() -> bool:
            clients = server.get("/api/lab/status")["clients"]
            return {one["node_id"] for one in clients} == set(names)

        wait_until_sync(here, what=f"{names} to be connected", timeout=60)

    def add(kt: Kt, name: str, node: str) -> tuple[str, str]:
        body = {
            "config_path": _creature(kt, name),
            "pwd": str(kt.work),
            "on_node": node,
        }
        made = server.post("/api/sessions/active/creature", body)
        return made["session_id"], made["creatures"][0]["creature_id"]

    def type_to(place: tuple[str, str], text: str, event_id: str):
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/input"
        body = {"content": text, "event_id": event_id}
        return server.post(path, body)["waiting"]

    def heard(server: Server) -> list[str]:
        """What reached the editor, in order."""
        path = f"/api/sessions/{editor[0]}/creatures/{editor[1]}/history"
        answer = server.http.get(path, params={"stream": "snapshot"})
        if answer.status_code != 200:
            return []
        said = [m["content"] for m in answer.json()["messages"] if m["role"] == "user"]
        return re.findall(
            r"page \d of the draft|Is it ready\?", "\n".join(map(str, said))
        )

    pages = [f"page {n} of the draft" for n in range(1, PAGES + 1)]
    with join(desk, "desk"), join(laptop, "laptop") as lid:
        with host.serve(*options) as server:
            connected("desk", "laptop")
            writer, editor = add(desk, "writer", "desk"), add(
                laptop, "editor", "laptop"
            )
            server.post(
                f"/api/sessions/topology/{writer[0]}/connect",
                {"sender": writer[1], "receiver": editor[1], "channel": "team"},
            )
            assert type_to(writer, "Send the draft", "first") is None
            wait_until_sync(lambda: pages[1] in heard(server), what="page 2")
            assert pages[-1] not in heard(server), "the writer was done too early"
        # Leaving the block ended the host at once; the writer goes on without it.

        with host.serve(*options, port=server.port) as server:
            connected("desk", "laptop")
            wait_until_sync(
                lambda: pages[-1] in heard(server), what="the last page", timeout=60
            )
            assert heard(server) == pages

            # The laptop goes off; what the user types for it waits.
            lid.kill()
            connected("desk")
            assert type_to(editor, "Is it ready?", "second")["machine"] == "laptop"

        with (
            host.serve(*options, port=server.port) as server,
            join(laptop, "laptop"),
        ):
            connected("desk", "laptop")
            resumed = server.http.post(
                f"/api/sessions/{editor[0]}/resume", json={"on_node": "laptop"}
            )
            assert resumed.status_code == 200, resumed.text
            wait_until_sync(
                lambda: heard(server)[-1:] == ["Is it ready?"],
                what="the message of the user",
                timeout=60,
            )
            assert heard(server) == [*pages, "Is it ready?"]
