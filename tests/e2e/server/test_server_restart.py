"""E2E journey: a crashed server comes back with its sessions still working.

Three real ``python -m kohakuterrarium.api.main`` processes share one config
and session directory; the only seam is the LLM (``KT_TEST_LLM_SCRIPT``).

1. Server 1 hosts: ``alpha`` (idle after a turn), ``beta`` (mid-turn),
   ``epsilon`` (idle, with a background bash job still running), a terrarium
   whose ``delta`` the user stopped, and ``gamma-gone`` (stopped by the user
   as a whole). Then all its processes are killed at once, as in a power cut.
2. Server 2 boots and restores on its own: alpha and the terrarium come back
   running, delta stays stopped, the user-stopped session stays stopped. beta and
   epsilon wait for the user, once in the list of what is to be decided; told to go
   on, beta keeps working and epsilon hears that its background job was killed. alpha
   chats again, and a message its client sends once more, not knowing that server 1
   had it, counts once.
3. Server 3 boots with ``KT_AUTO_RESUME=0`` after a graceful stop of
   server 2: nothing is restored.

A second journey ends ``kt serve`` alone, once by its process id and once with
``kt serve stop``: the process of the creatures closes its sessions both times, and only
after the stop does a turn go on by itself. The session of the first time comes back as one
from elsewhere; loaded again, it still waits for the user in every list.

A third ends the server alone while a goal is at work, and starts it again before the process
of the creatures has ended: the session is said to wait for that one, which does not go on
with its turn, and then comes back with its goal.
"""

import json
import os
import subprocess
import sys
import threading
import time
from contextlib import closing, suppress
from pathlib import Path

import httpx
import psutil
import pytest
from websockets.sync.client import connect

from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.store import SessionStore

from tests.e2e._kt import Kt
from tests.e2e._words import started, telling
from tests.helpers.network.ports import OWN_CONNECTIONS, free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

LONG_REPLY = "Working through the long task step by step. " * 40


def _write_fixtures(root: Path) -> tuple[Path, Path, Path, Path]:
    creature = root / "creatures" / "probe"
    creature.mkdir(parents=True)
    (creature / "config.yaml").write_text(
        "name: probe\nversion: '1.0'\nsystem_prompt: You are a test creature.\n"
        "tools: []\nsubagents: []\n",
        encoding="utf-8",
    )
    jobber = root / "creatures" / "jobber"
    jobber.mkdir(parents=True)
    (jobber / "config.yaml").write_text(
        "name: jobber\nsystem_prompt: You run jobs.\ntool_format: bracket\n"
        "tools:\n  - name: bash\n    type: builtin\n",
        encoding="utf-8",
    )
    shell_type = "powershell" if sys.platform == "win32" else "bash"
    sleeper = f'"{Path(sys.executable).as_posix()}" -c "import time; time.sleep(90)"'
    if sys.platform == "win32":
        sleeper = "& " + sleeper
    recipe = root / "terrariums" / "pair"
    recipe.mkdir(parents=True)
    rel = os.path.relpath(creature, recipe).replace("\\", "/")
    (recipe / "terrarium.yaml").write_text(
        "terrarium:\n  name: pair\n  creatures:\n"
        f"    - {{ name: gamma, base_config: '{rel}' }}\n"
        f"    - {{ name: delta, base_config: '{rel}' }}\n",
        encoding="utf-8",
    )
    script = root / "llm-script.json"
    script.write_text(
        json.dumps(
            {
                "script": [
                    {"response": "Quick answer.", "match": "quick question"},
                    {
                        "response": LONG_REPLY,
                        "match": "long task",
                        "delay_per_chunk": 0.2,
                    },
                    {
                        "response": "[/bash]\n@@run_in_background=true\n"
                        f"@@type={shell_type}\n{sleeper}\n[bash/]",
                        "match": "start the sleeper",
                    },
                    {
                        "response": "Continuing the task.",
                        "match": "runs you, restarted",
                    },
                    "OK",
                ]
            }
        ),
        encoding="utf-8",
    )
    return creature, jobber, recipe, script


class _Server:
    def __init__(self, root: Path, script: Path, *, auto_resume: bool = True) -> None:
        self.port = free_port()
        env = {
            **os.environ,
            "KT_CONFIG_DIR": str(root / "config"),
            "KT_SESSION_DIR": str(root / "sessions"),
            "KT_TEST_LLM_SCRIPT": str(script),
            "KT_AUTO_RESUME": "1" if auto_resume else "0",
        }
        log = root / f"server-{self.port}.log"
        self.log = open(log, "w", encoding="utf-8")  # noqa: SIM115
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "kohakuterrarium.api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
            ],
            env=telling(log, env),
            stdout=self.log,
            stderr=subprocess.STDOUT,
        )
        started(self.proc, "the server", log)
        self.base = f"http://127.0.0.1:{self.port}"
        self.client = httpx.Client(
            base_url=self.base, timeout=60, limits=OWN_CONNECTIONS
        )
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                if self.client.get("/healthz").status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited early, see {self.log.name}")
            time.sleep(0.3)
        raise RuntimeError("server did not come up")

    def power_off(self) -> None:
        """End it and all it started in one moment."""
        server = psutil.Process(self.proc.pid)
        every = [server, *server.children(recursive=True)]
        for process in every:
            with suppress(psutil.NoSuchProcess):
                process.kill()
        psutil.wait_procs(every, 20)
        self.proc.wait()
        self.client.close()
        self.log.close()

    def stop(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.client.close()
        self.log.close()


def _wait(predicate, timeout=60.0, step=0.3):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(step)
    raise AssertionError("condition not met in time")


def _type(server: "_Server", sid: str, cid: str, event_ids: list[str]) -> str:
    """Type the quick question under each id; what the creature answers to the last."""
    base = server.base.replace("http", "ws", 1)
    with connect(f"{base}/ws/sessions/{sid}/creatures/{cid}/chat") as chat:
        for event_id in event_ids:
            frame = {"type": "input", "content": "quick question", "event_id": event_id}
            chat.send(json.dumps(frame))
        frame, said = {}, ""
        while frame.get("event_id") != event_ids[-1]:
            frame = json.loads(chat.recv(timeout=60))
        while frame["type"] != "idle":
            frame = json.loads(chat.recv(timeout=60))
            said += frame["content"] if frame["type"] == "text" else ""
        return said


def _creatures(client: httpx.Client, sid: str) -> list[dict]:
    return client.get(f"/api/sessions/active/{sid}/creatures").json()


def _history(
    client: httpx.Client, sid: str, cid: str, stream: str = "snapshot"
) -> dict:
    return client.get(
        f"/api/sessions/{sid}/creatures/{cid}/history", params={"stream": stream}
    ).json()


def _sessions_by_name(client: httpx.Client) -> dict[str, dict]:
    return {row["name"]: row for row in client.get("/api/sessions/active").json()}


def test_crashed_server_restores_running_sessions(tmp_path):
    creature, jobber, recipe, script = _write_fixtures(tmp_path)
    pwd = str(tmp_path)

    # --- server 1: four sessions in four states, then a hard kill --------
    s1 = _Server(tmp_path, script)
    try:
        alpha = s1.client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature), "pwd": pwd, "name": "alpha"},
        ).json()
        said = _type(s1, alpha["session_id"], alpha["agent_id"], ["first"])
        assert said == "Quick answer."

        gone = s1.client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature), "pwd": pwd, "name": "gamma-gone"},
        ).json()
        assert (
            s1.client.delete(
                f"/api/sessions/active/agents/{gone['agent_id']}"
            ).status_code
            == 200
        )

        pair = s1.client.post(
            "/api/sessions/active/terrariums",
            json={"config_path": str(recipe), "pwd": pwd, "name": "pair-run"},
        ).json()
        pair_sid = pair["terrarium_id"]
        delta = next(c for c in _creatures(s1.client, pair_sid) if c["name"] == "delta")
        assert (
            s1.client.post(
                f"/api/sessions/{pair_sid}/creatures/{delta['creature_id']}/stop"
            ).status_code
            == 200
        )

        # epsilon's turn ends with a background job still running.
        epsilon = s1.client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(jobber), "pwd": pwd, "name": "epsilon"},
        ).json()
        s1.client.post(
            f"/api/sessions/{epsilon['session_id']}/creatures/{epsilon['agent_id']}/chat",
            json={"message": "start the sleeper"},
        )
        epsilon_history = _wait(
            lambda: (
                lambda h: (
                    h
                    if not h.get("is_processing")
                    and any(m.get("role") == "assistant" for m in h["messages"])
                    else None
                )
            )(_history(s1.client, epsilon["session_id"], epsilon["agent_id"]))
        )
        assert epsilon_history["messages"], epsilon_history

        beta = s1.client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature), "pwd": pwd, "name": "beta"},
        ).json()
        threading.Thread(
            target=lambda: _quiet_post(
                s1.base,
                f"/api/sessions/{beta['session_id']}/creatures/{beta['agent_id']}/chat",
                {"message": "long task"},
            ),
            daemon=True,
        ).start()
        _wait(
            lambda: _history(s1.client, beta["session_id"], beta["agent_id"]).get(
                "is_processing"
            )
        )
        time.sleep(6)  # past one heartbeat, mid-reply
        epsilon_before_crash = _history(
            s1.client, epsilon["session_id"], epsilon["agent_id"]
        )
        assert epsilon_before_crash.get("live_job_ids"), (
            "The sleeper must still be running before the crash",
            epsilon_before_crash["messages"],
        )
    finally:
        s1.power_off()

    # --- server 2: restores on its own -----------------------------------
    s2 = _Server(tmp_path, script)
    try:
        state = _wait(
            lambda: (lambda st: st if not st["running"] else None)(
                s2.client.get("/api/sessions/restore-state").json()
            ),
            timeout=120,
        )
        assert state["enabled"] is True
        assert [o["status"] for o in state["outcomes"]] == ["restored"] * 4, state[
            "outcomes"
        ]
        assert [(r["restored_this_boot"], r["failed"]) for r in state["rows"]] == [
            (True, None)
        ] * 4
        sessions = _sessions_by_name(s2.client)
        names = {row["session_id"]: name for name, row in sessions.items()}
        by_name = {names[o["session_id"]]: o for o in state["outcomes"]}
        pair_name = next(n for n in by_name if n not in ("alpha", "beta", "epsilon"))
        assert set(by_name) == {"alpha", "beta", "epsilon", pair_name}

        # The hard kill took epsilon's background job down; epsilon is told.
        killed = by_name["epsilon"]["killed"]["epsilon"]
        assert [(job["kind"], job["name"]) for job in killed] == [("tool", "bash")]
        assert by_name["epsilon"]["interrupted"] == []
        assert by_name["alpha"]["killed"] == {}
        epsilon2 = _creatures(s2.client, sessions["epsilon"]["session_id"])[0]
        beta2 = _creatures(s2.client, sessions["beta"]["session_id"])[0]

        def _waiting() -> dict[str, dict]:
            rows = s2.client.get("/api/sessions/open").json()
            return {row["title"]: row for row in rows if row["cut_off"]}

        # What it had done nobody knows, so nothing is done again before the user says so.
        waiting = _wait(lambda: (w := _waiting()).keys() >= {"beta", "epsilon"} and w)
        assert waiting.keys() == {"beta", "epsilon"}
        for row in waiting.values():
            (cut,) = row["cut_off"]
            assert (row["to_decide"], cut["crashed"]) == (1, False)
        for name, creature_ in (("beta", beta2), ("epsilon", epsilon2)):
            sid = sessions[name]["session_id"]
            shown = _history(s2.client, sid, creature_["creature_id"])
            assert not shown["is_processing"]
            assert "Continuing the task." not in str(shown["messages"])
        for name in waiting:
            answer = s2.client.post(
                f"/api/sessions/{sessions[name]['session_id']}/go-on",
                json={"id": waiting[name]["cut_off"][0]["id"]},
            )
            assert len(answer.json()["going"]) == 1

        def _epsilon_told():
            where = sessions["epsilon"]["session_id"], epsilon2["creature_id"]
            history = _history(s2.client, *where)
            events = _history(s2.client, *where, stream="events")["events"]
            told = [
                event["content"]
                for event in map(as_shown, events)
                if event["type"] == "trigger_fired"
            ]
            replied = any(
                "Continuing the task." in str(m.get("content"))
                for m in history["messages"]
                if m["role"] == "assistant"
            )
            return told if told and replied else None

        told = _wait(_epsilon_told, timeout=60)
        assert len(told) == 1
        assert f"tool `bash` (command=" in told[0]
        assert f"job {killed[0]['job_id']}" in told[0]
        assert (by_name["beta"]["interrupted"], by_name["beta"]["stopped"]) == (
            ["beta"],
            [],
        )
        assert (by_name["alpha"]["interrupted"], by_name["alpha"]["stopped"]) == (
            [],
            [],
        )
        assert (by_name[pair_name]["interrupted"], by_name[pair_name]["stopped"]) == (
            [],
            ["delta"],
        )
        assert "gamma-gone" not in sessions
        pair_creatures = {
            c["name"]: c
            for c in _creatures(s2.client, sessions[pair_name]["session_id"])
        }
        assert pair_creatures["gamma"]["running"] is True
        assert pair_creatures["delta"]["running"] is False

        seen: list = []

        def _beta_continued():
            msgs = _history(
                s2.client, sessions["beta"]["session_id"], beta2["creature_id"]
            )["messages"]
            seen[:] = [(m["role"], str(m.get("content"))[:80]) for m in msgs]
            users = [
                m["content"]
                for m in msgs
                if m["role"] == "user" and isinstance(m["content"], str)
            ]
            replies = [m["content"] for m in msgs if m["role"] == "assistant"]
            return any("runs you, restarted" in u for u in users) and any(
                "Continuing the task." in (r or "") for r in replies
            )

        try:
            _wait(_beta_continued, timeout=60)
        except AssertionError:
            raise AssertionError(f"beta never continued; history: {seen}") from None

        alpha2 = _creatures(s2.client, sessions["alpha"]["session_id"])[0]
        alpha_sid = sessions["alpha"]["session_id"]
        said = _type(s2, alpha_sid, alpha2["creature_id"], ["first", "second"])
        assert said == "Quick answer."
        alpha_users = [
            m["content"]
            for m in _history(
                s2.client, sessions["alpha"]["session_id"], alpha2["creature_id"]
            )["messages"]
            if m["role"] == "user"
        ]
        assert alpha_users == ["quick question", "quick question"]
    finally:
        s2.stop()

    # --- server 3: auto-resume off ----------------------------------------
    s3 = _Server(tmp_path, script, auto_resume=False)
    try:
        state = s3.client.get("/api/sessions/restore-state").json()
        assert state["enabled"] is False and state["outcomes"] == []
        assert s3.client.get("/api/sessions/active").json() == []
        assert len(state["rows"]) == 4

        # History: persisted names, first-turn summaries, the latest exchange,
        # and why each session is down (server 2 stopped; gamma-gone by the user).
        listing = s3.client.get(
            "/api/sessions", params={"refresh": "true", "limit": 50}
        ).json()["sessions"]
        by_title = {row["title"]: row for row in listing if row["title"]}
        assert {"alpha", "beta", "pair-run", "gamma-gone"} <= set(by_title)
        alpha_row = by_title["alpha"]
        assert (alpha_row["summary"], alpha_row["summary_source"]) == (
            "quick question",
            "heuristic",
        )
        assert (
            alpha_row["last_user"],
            alpha_row["last_reply"],
            alpha_row["turn_count"],
        ) == ("quick question", "Quick answer.", 2)
        # On Windows nothing asks a process to end: `stop` ends the server by force there.
        ended = "crash" if sys.platform == "win32" else "shutdown"
        assert alpha_row["stop_reason"] == ended
        assert by_title["gamma-gone"]["stop_reason"] == "user"
        quote = s3.client.get(
            f"/api/sessions/{alpha_row['name']}/exchanges", params={"limit": 3}
        ).json()
        assert [(e["turn"], e["user"], e["reply"]) for e in quote["exchanges"]] == [
            (1, "quick question", "Quick answer."),
            (2, "quick question", "Quick answer."),
        ]
        edited = s3.client.put(
            f"/api/sessions/{alpha_row['name']}/summary/text",
            json={"text": "Alpha smoke run"},
        ).json()
        assert edited["summary"]["source"] == "user"
        found = s3.client.get("/api/sessions", params={"search": "smoke"}).json()[
            "sessions"
        ]
        assert [row["title"] for row in found] == ["alpha"]
        assert (
            s3.client.get("/api/settings/session-summary").json()["source_override"]
            == "heuristic"
        )
    finally:
        s3.stop()


def _quiet_post(base: str, path: str, body: dict) -> None:
    try:
        httpx.post(base + path, json=body, timeout=120)
    except httpx.HTTPError:
        pass


def test_only_an_end_that_was_asked_for_lets_a_turn_go_on_by_itself(tmp_path):
    long = {"response": LONG_REPLY, "match": "long task", "delay_per_chunk": 0.2}
    goes_on = {"response": "Continuing the task.", "match": "runs you, restarted"}
    kt = Kt(tmp_path / "home", [long, goes_on, long, goes_on])
    creature, *_ = _write_fixtures(tmp_path)
    # A server brings back what one at the same port had.
    port = str(free_port())

    with kt.serve(port=int(port)) as server:
        body = {"config_path": str(creature), "pwd": str(kt.work), "name": "beta"}
        made = server.post("/api/sessions/active/creature", body)
        sid, cid = made["session_id"], made["creatures"][0]["creature_id"]
        path = f"/api/sessions/{sid}/creatures/{cid}"

        def works() -> bool:
            page = client.get(f"{path}/history", params={"stream": "events"}).json()
            return page["is_processing"] and bool(page["live"]["text"])

        def went_on() -> int:
            shown = client.get(f"{path}/history", params={"stream": "snapshot"})
            # Nothing yet while the server still brings the session back.
            said = shown.json().get("messages") or []
            return str(said).count("Continuing the task.")

        def left_open() -> list[dict]:
            [row] = client.get("/api/sessions/open").json()
            return row["cut_off"]

        client = server.http
        server.post(f"{path}/input", {"content": "long task", "event_id": "one"})
        wait_until_sync(works, what="the first long turn", timeout=60)
        server.kill()
    # The process of the creatures sees that its server is gone, saves and ends.
    wait_until_sync(lambda: not kt.runs(), what="the last process", timeout=60)
    # Nothing in the file says any more that it was made on this computer.
    (saved,) = kt.sessions(".kohakutr")
    with closing(SessionStore(saved)) as store:
        store.meta["own_parts"] = {}

    assert kt.run("serve", "start", "--port", port).returncode == 0
    client = httpx.Client(
        base_url=f"http://127.0.0.1:{port}", timeout=60, limits=OWN_CONNECTIONS
    )
    try:
        wait_until_sync(left_open, what="the turn that was cut off", timeout=60)
        [cut] = left_open()
        assert (cut["creatures"], cut["unexpected"]) == (["beta"], True)
        assert not cut["crashed"] and not went_on()

        def left_out() -> list[dict]:
            found = client.get(f"/api/sessions/active/{sid}/creatures").json()
            return [part for one in found for part in one["standing"]]

        def asks() -> tuple:
            [row] = client.get("/api/sessions/open").json()
            turn = client.get(f"/api/sessions/active/{sid}").json()["creatures"][0]
            return row["cut_off"], row["to_decide"], turn["turn"]["cut_off"]

        # Used with all that its file names, or closed and opened by hand: the lists ask
        # the same as the chat, about the same end of KT.
        assert left_out() and asks() == ([cut], 1, True)
        used = client.post(f"/api/sessions/active/{sid}/use-all-parts")
        assert used.json() == {"session_id": sid} and not left_out()
        assert asks() == ([cut], 1, True)
        client.delete(f"/api/sessions/active/{sid}").raise_for_status()
        client.post(f"/api/sessions/{saved.stem}/resume").raise_for_status()
        assert asks() == ([cut], 1, True) and not went_on()

        answer = client.post(f"/api/sessions/{sid}/go-on", json={"id": cut["id"]})
        assert len(answer.json()["going"]) == 1
        wait_until_sync(lambda: went_on() == 1, what="the turn to go on", timeout=60)

        again = {"content": "long task", "event_id": "two"}
        client.post(f"{path}/input", json=again).raise_for_status()
        wait_until_sync(works, what="the second long turn", timeout=60)
        assert kt.run("serve", "stop").returncode == 0
        wait_until_sync(lambda: not kt.runs(), what="the last process", timeout=60)
        assert kt.run("serve", "start", "--port", port).returncode == 0
        wait_until_sync(lambda: went_on() == 2, what="the second to go on", timeout=60)
        assert not left_open()
    finally:
        client.close()
        kt.run("serve", "stop")


def test_a_session_waits_for_the_process_that_a_killed_server_left(tmp_path):
    long = {"response": LONG_REPLY, "delay_per_chunk": 0.2}
    kt = Kt(tmp_path / "home", [long] * 4)
    creature, *_ = _write_fixtures(tmp_path)
    port = free_port()

    def is_node(process: psutil.Process) -> bool:
        return "kohakuterrarium.serving.node" in process.cmdline()

    with kt.serve(port=port) as server:
        body = {"config_path": str(creature), "pwd": str(kt.work), "name": "beta"}
        made = server.post("/api/sessions/active/creature", body)
        sid, cid = made["session_id"], made["creatures"][0]["creature_id"]
        path = f"/api/sessions/{sid}/creatures/{cid}"

        def works() -> bool:
            page = client.get(f"{path}/history", params={"stream": "events"}).json()
            return page.get("is_processing") and bool(page["live"]["text"])

        client = server.http
        server.post(f"{path}/command", {"command": "goal", "args": "Do it."})
        wait_until_sync(works, what="the goal to be at work", timeout=60)
        children = psutil.Process(server.process.pid).children(recursive=True)
        nodes = list(filter(is_node, children))
        # So slow to end that the next server is there before.
        for node in nodes:
            node.suspend()
        server.kill()
    try:
        with kt.serve(port=port) as server:
            client = server.http

            def row() -> dict:
                [found] = server.get("/api/sessions/open")
                return found

            wait_until_sync(
                lambda: row().get("former_ends"), what="the wait to be told"
            )
            assert (row()["stop_reason"], row()["is_live"]) == ("coming", False)
            for node in nodes:
                node.resume()
            # Its turn would take a minute.
            assert not psutil.wait_procs(nodes, 15)[1]
            wait_until_sync(lambda: row()["is_live"], what="the session to be back")
            assert not row().get("former_ends")
            wait_until_sync(works, what="the goal to go on", timeout=60)
    finally:
        for node in nodes:
            with suppress(psutil.NoSuchProcess):
                node.kill()
