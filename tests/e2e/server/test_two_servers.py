"""Two KT servers of one user on one computer share a home, and a Gems lives in one of them.

It wakes and is changed there only; the other one shows it, says of each open session that
it is open in another KT instead of "cut off", and lets the Gems live once the first ended.
"""

import httpx
import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

CREATURE = "name: solo\nsystem_prompt: Hi.\ninput: {type: none}\n"


def test_a_gems_lives_in_one_of_two_servers(tmp_path):
    kt = Kt(tmp_path / "home", [{"response": f"Answer {n}."} for n in range(20)])
    solo = tmp_path / "solo"
    solo.mkdir()
    (solo / "config.yaml").write_text(CREATURE, "utf-8")

    def gems(server) -> dict[str, str]:
        return {gem["id"]: gem["state"] for gem in server.get("/api/gems")}

    def diary(server) -> list[dict]:
        return server.get("/api/gems/ruby/diary")["entries"]

    def saved(server) -> dict[str, dict]:
        rows = server.get("/api/sessions")["sessions"]
        return {"ruby" if row["kept_by"] else "solo": row for row in rows}

    with kt.serve() as first, kt.serve() as second:
        month = second.get("/api/gems/options/month")
        assert float(month["rhythms"]["day"]["usd"]) > 1 and not month["measured"]
        settings = {"timezone": "UTC", "slots": ["03:00"]}
        ruby = first.post("/api/gems", {"name": "Ruby", "settings": settings})
        assert ruby["id"] == "ruby"
        made = {"config_path": str(solo), "pwd": str(tmp_path)}
        first.post("/api/sessions/active/creature", made)
        wait_until_sync(lambda: diary(first), what="its first wake", timeout=60)

        # The other one is told that it is there, and has no say over it.
        refused = second.http.post("/api/gems", json={"name": "Ruby"})
        assert (refused.status_code, gems(second)) == (409, {"ruby": "elsewhere"})
        asked = [("GET", "/diary"), ("POST", "/wake"), ("PATCH", ""), ("DELETE", "")]
        for method, path in asked:
            body = None if method in ("GET", "DELETE") else {}
            answer = second.http.request(method, f"/api/gems/ruby{path}", json=body)
            assert answer.status_code == 409, answer.text
        assert {name: row["stop_reason"] for name, row in saved(second).items()} == {
            "ruby": "elsewhere",
            "solo": "elsewhere",
        }
        name = saved(second)["solo"]["name"]
        busy = second.http.post(f"/api/sessions/{name}/resume", json={})
        assert busy.status_code == 409 and str(first.port) in busy.json()["detail"]

        # The first one is ended at once: its life goes on in the other one.
        before = diary(first)
        first.kill()
        # Its process with the sessions outlives it for a moment.
        wait_until_sync(
            lambda: saved(second)["solo"]["stop_reason"] == "crash",
            what="the session to be free",
            timeout=30,
        )
        # Only a server with that port brings it back, which is said here.
        assert saved(second)["solo"]["of_port"] == first.port

        def lives_here() -> bool:
            try:
                return gems(second)["ruby"] != "elsewhere"
            except httpx.HTTPError:
                return False

        wait_until_sync(lives_here, what="the Gems to live on", timeout=90)
        assert diary(second)[-1]["said"] == before[-1]["said"] == "Answer 0."
        second.post("/api/gems/ruby/wake", {})
        wait_until_sync(
            lambda: len(diary(second)) == 2, what="a wake there", timeout=60
        )
