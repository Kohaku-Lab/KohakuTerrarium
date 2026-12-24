"""Complete authenticated tool workflows through the real MCP HTTP SDK."""

import asyncio
import base64
import hashlib
import json
import os
import socket
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from kohakuterrarium.api.mcp_tools import create_app
from kohakuterrarium.mcp_server.config import GlobalToolsConfig
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.service import is_running, status
from kohakuterrarium.mcp_server.workspaces import WorkspaceRegistry
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until_sync


def _held_code(release: str, then: str) -> str:
    """Python code that runs ``then`` once the file ``release`` exists."""
    return (
        "import time\n"
        "from pathlib import Path\n"
        "deadline = time.monotonic() + 60\n"
        f"while not Path({release!r}).exists():\n"
        "    assert time.monotonic() < deadline, 'the test never released this job'\n"
        "    time.sleep(0.01)\n"
        f"{then}"
    )


# ``start`` waits this long for a public address, which none of these ever gets.
PUBLIC_WAIT_S = "2"


class _Endpoint:
    """An MCP endpoint of its own, driven with the command as a person does."""

    def __init__(self, folder: Path, name: str = "home"):
        self.folder, self.home = folder, folder / name
        self.store = EndpointStore(self.home)

    def cli(self, command, *extra, attempts=8):
        starts = command in {"start", "restart"}
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "kohakuterrarium",
                "mcp-serve",
                *command.split(),
                "--home-dir",
                str(self.home),
                *([] if command == "url" else ["--json"]),
                *(["--wait", PUBLIC_WAIT_S] if starts else []),
                *map(str, extra),
            ],
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src"),
                "TUNNEL_TOKEN": "unrelated-token",
                "TUNNEL_CRED_CONTENTS": "unrelated-credentials",
                "KT_CONFIG_DIR": str(self.home),
            },
            cwd=self.folder,
            timeout=90,
        )
        assert completed.stdout.strip(), completed.stderr
        text = completed.stdout.strip().splitlines()[-1]
        result = text if command == "url" else json.loads(text)
        if completed.returncode and command != "url":
            print(command, completed.returncode, result, completed.stderr)
        # A busy machine may need longer than ``--wait`` to start Python.
        if starts and attempts > 1 and "its instance lock" in str(result.get("error")):
            return self.cli("start", *extra, attempts=attempts - 1)
        return completed.returncode, result

    def set_up(self, *options):
        code, answer = self.cli("setup", "--non-interactive", *options)
        assert code == 0, answer
        return answer

    def settled(self, predicate):
        """Poll ``status`` until ``predicate`` holds, and return it."""
        last = {}

        def poll():
            nonlocal last
            last = status(self.store)
            return predicate(last)

        wait_until_sync(poll, interval=0.05, what="endpoint state")
        return last

    def start(self):
        self.cli("start")
        return self.settled(lambda s: s["local_ready"])

    async def call(self, name, args=None):
        record = self.store.load_active(self.store.runtime()["run_id"])
        async with httpx.AsyncClient(trust_env=False) as http:
            async with streamable_http_client(
                f"http://127.0.0.1:{record.port}/mcp/{record.secret}",
                http_client=http,
            ) as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    return await client.call_tool(name, args or {})

    async def workspaces(self):
        listed = (await self.call("workspaces")).structuredContent["workspaces"]
        return {one["workspace_id"]: one for one in listed}

    def end(self):
        if not self.store.record_path.exists():
            return
        try:
            self.cli("stop")
        finally:
            if is_running(self.store):
                os.kill(self.store.runtime()["pid"], signal.SIGTERM)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def endpoint(tmp_path):
    """One that is set up behind an address of the user's own, and not started."""
    endpoint = _Endpoint(tmp_path)
    address = ("--mode", "external", "--origin", "https://kt-mcp-test.invalid")
    endpoint.set_up(*address, "--port", _free_port())
    yield endpoint
    endpoint.end()


@pytest.fixture
def workspace(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "note.txt").write_text("original")
    return folder


class TestTheCommand:
    """What ``kt mcp-serve`` does to a real endpoint process."""

    async def test_a_record_of_the_former_kind_becomes_an_endpoint(
        self, tmp_path, workspace
    ):
        endpoint = _Endpoint(tmp_path)
        identity = os.path.normcase(str(workspace.resolve()))
        old_root = tmp_path / "legacy"
        folder = old_root / hashlib.sha256(identity.encode()).hexdigest()[:32]
        folder.mkdir(parents=True)
        tools = tmp_path / "legacy-tools.json"
        tools.write_text(
            json.dumps({"workspace": str(workspace), "tools": [{"name": "read"}]})
        )
        record = folder / "connection.json"
        record.write_text(
            json.dumps(
                {
                    "version": 1,
                    "workspace": identity,
                    "secret": "a" * 43,
                    "public_origin": "https://kt-mcp-test.invalid",
                    "port": _free_port(),
                    "tunnel": "external",
                    "tools_config": str(tools),
                }
            )
        )
        before = record.read_bytes()
        where = ("--workspace", workspace, "--legacy-state-dir", old_root)
        code, migrated = endpoint.cli("migrate", *where, "--name", "legacy")
        try:
            assert code == 0 and migrated["migrated"] and not migrated["running"]
            assert endpoint.store.load().secret != "a" * 43
            endpoint.start()
            # ``start`` makes the folder it ran in a workspace, too.
            assert "legacy" in (places := await endpoint.workspaces())
            assert len(places) == 2
            note = {"workspace_id": "legacy", "path": "note.txt"}
            read = await endpoint.call("read", note)
            assert not read.isError and "original" in read.structuredContent["output"]
            code = {"workspace_id": "legacy", "code": "print('disabled')"}
            assert (await endpoint.call("python", code)).isError
            assert record.read_bytes() == before
        finally:
            endpoint.end()

    async def test_workspaces_jobs_and_a_crash(self, endpoint, tmp_path, workspace):
        cli, call, store = endpoint.cli, endpoint.call, endpoint.store
        store.registry.path.write_text('{"version": 1}')
        code, malformed = cli("workspace list")
        assert code == 1 and "Invalid workspace registry" in malformed["error"]
        store.registry.path.unlink()

        (code, first_start), (_, racing) = await asyncio.gather(
            asyncio.to_thread(cli, "start"), asyncio.to_thread(cli, "start")
        )
        assert code == 1
        started = endpoint.settled(
            lambda s: s["local_ready"] and s["management"]["state"] == "ready"
        )
        assert not started["public_ready"]
        assert first_start["run_id"] == racing["run_id"] == started["run_id"]
        # ``start`` made the folder it ran in a workspace, once.
        ((here, place),) = (await endpoint.workspaces()).items()
        assert Path(place["path"]).samefile(tmp_path)
        assert cli("workspace remove", here)[0] == 0
        assert await endpoint.workspaces() == {}
        code, registered = cli("workspace add", "first", "./project")
        assert code == 0, registered
        assert Path(registered["path"]).samefile(workspace)
        assert cli("workspace add", "second", workspace)[0] == 0
        assert cli("url")[1] == store.load().url
        listed = await endpoint.workspaces()
        assert {one["state"] for one in listed.values()} == {"unloaded"}
        note = {"workspace_id": "first", "path": "note.txt"}
        assert not (await call("read", note)).isError
        blocked = await call(
            "write", {"workspace_id": "second", "path": "note.txt", "content": "bad"}
        )
        assert blocked.isError and (workspace / "note.txt").read_text() == "original"
        assert (await call("python", {"code": "print('missing workspace')"})).isError
        job = {
            "workspace_id": "first",
            "code": "import time; time.sleep(60)",
            "run_in_background": True,
        }
        old_job = (await call("python", job)).structuredContent["job_id"]

        # A command file that cannot be read stops the commands, not the endpoint.
        saved_control = store.control_path.read_bytes()
        store.control_path.write_text("{broken", encoding="utf-8")

        def managed(state):
            return lambda s: s.get("management", {}).get("state") == state

        endpoint.settled(managed("degraded"))
        broken = store.runtime()
        assert broken["state"] == "degraded" and broken["local_ready"]
        assert broken["instance_id"] == started["instance_id"]
        code, snapshot = cli("workspace list")
        assert code == 0 and snapshot["source"] == "registry_snapshot"
        assert {
            one["workspace_id"]: one["state"] for one in snapshot["workspaces"]
        } == {
            "first": "unknown",
            "second": "unknown",
        }
        assert store.control_path.read_text() == "{broken"
        assert not (await call("read", note)).isError
        asked = await call("job_status", {"workspace_id": "first", "job_id": old_job})
        assert asked.structuredContent["state"] == "running"
        store.control_path.write_bytes(saved_control)
        endpoint.settled(managed("ready"))

        elsewhere = {"workspace_id": "second", "job_id": old_job}
        assert (await call("job_status", elsewhere)).isError
        assert cli("workspace remove", "first")[0] == 1
        assert cli("workspace remove", "first", "--force")[0] == 0
        assert cli("workspace add", "first", workspace)[0] == 0
        gone = {"workspace_id": "first", "job_id": old_job}
        assert (await call("job_status", gone)).isError
        code = {"workspace_id": "first", "code": "print('before crash')"}
        done = (await call("python", code)).structuredContent
        assert "before crash" in done["output"]

        # Another home has an endpoint of its own, which a crash here leaves alone.
        other = _Endpoint(tmp_path, "other-home")
        address = ("--mode", "external", "--origin", "https://other.invalid")
        other.set_up(*address, "--port", _free_port())
        try:
            peer = other.start()
            assert peer["instance_id"] != started["instance_id"]
            assert set(await other.workspaces()) == {here}
            assert cli("rotate")[0] == 1
            os.kill(
                store.runtime()["pid"],
                signal.SIGTERM if os.name == "nt" else signal.SIGKILL,
            )
            wait_until_sync(lambda: not is_running(store), what="the crash")
            left = {
                "run_id": started["run_id"],
                "request_id": "stale-command",
                "operation": "add",
                "name": "stale",
                "path": str(workspace),
            }
            store.control_path.write_text(json.dumps(left))
            store.response_path.write_text("{broken")
            restarted = endpoint.start()
            assert restarted["run_id"] != started["run_id"]
            assert restarted["instance_id"] != started["instance_id"]
            assert cli("workspace add", "after-restart", workspace)[0] == 0
            assert "stale" not in store.registry.read()
            stale = await call(
                "job_status", {"workspace_id": "first", "job_id": done["job_id"]}
            )
            assert stale.isError
            assert "restart" in stale.structuredContent["recovery_hint"]
            assert other.cli("status")[1]["instance_id"] == peer["instance_id"]
        finally:
            other.end()

    async def test_new_tools_and_a_new_secret_count_from_the_next_start(
        self, endpoint, workspace
    ):
        cli, call, store = endpoint.cli, endpoint.call, endpoint.store
        original = store.load()
        started = endpoint.start()
        assert cli("workspace add", "first", workspace)[0] == 0
        settings = endpoint.home / "tools.json"
        only_read = json.dumps({"tools": [{"name": "read"}]})
        settings.write_text(only_read)
        endpoint.set_up("--config", settings)
        settings.write_text("tools: [\n")
        code, pending = cli("status")
        assert code == 0 and pending["local_ready"]
        assert pending["instance_id"] == started["instance_id"]
        assert pending["configured"]["tools_revision"] == "invalid"
        assert pending["active"]["tools_revision"] != "invalid"
        settings.write_text(only_read)
        assert cli("workspace add", "third", workspace)[0] == 0
        run = await call(
            "python", {"workspace_id": "third", "code": "print('snapshot')"}
        )
        assert not run.isError and "snapshot" in run.structuredContent["output"]

        assert cli("stop")[1]["state"] == "stopped"
        assert cli("rotate")[0] == 0
        rotated = store.load()
        assert rotated.secret != original.secret
        endpoint.start()
        async with httpx.AsyncClient(trust_env=False) as http:
            rejected = await http.get(
                f"http://127.0.0.1:{rotated.port}/mcp/{original.secret}"
            )
        assert rejected.status_code == 404
        code = {"workspace_id": "first", "code": "print('disabled')"}
        assert (await call("python", code)).isError
        note = {"workspace_id": "first", "path": "note.txt"}
        assert not (await call("read", note)).isError
        assert cli("stop")[1]["state"] == "stopped"

        endpoint.set_up("--clear-config")
        endpoint.start()
        assert not (await call("python", code)).isError

    async def test_a_way_in_that_fails_leaves_the_work_running(
        self, endpoint, tmp_path, workspace
    ):
        call, home = endpoint.call, endpoint.home
        with socket.socket() as occupied:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            endpoint.set_up("--port", occupied.getsockname()[1])
            code, collision = endpoint.cli("start")
            assert code == 1
            if collision["state"] == "starting":
                # A slow supervisor outlives --wait before it reaches the port.
                collision = endpoint.settled(lambda s: s["state"] != "starting")
            assert "unavailable" in collision["error"]

        tunnel_log = endpoint.store.directory / "tunnel.log"
        tunnel_log.mkdir()
        (home / "http").write_text(
            "import json,sys,time\nfrom pathlib import Path\n"
            "with Path('ingress-observed.jsonl').open('a') as f:\n"
            "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "time.sleep(.2)\nraise SystemExit(1)\n"
        )
        program = ("--mode", "ngrok", "--ngrok-bin", sys.executable)
        endpoint.set_up(*program, "--port", _free_port())
        endpoint.cli("start")
        failed = endpoint.settled(
            lambda s: s["local_ready"] and "launch" in (s.get("error") or "")
        )
        assert endpoint.cli("workspace add", "first", workspace)[0] == 0
        release = tmp_path / "release"
        job = {
            "workspace_id": "first",
            "code": _held_code(str(release), "print('survived')"),
            "run_in_background": True,
        }
        held = (await call("python", job)).structuredContent["job_id"]
        tunnel_log.rmdir()
        active = endpoint.store.load()
        endpoint.set_up("--mode", "external", "--origin", "https://next.invalid")
        pending = endpoint.start()
        assert pending["instance_id"] == failed["instance_id"]
        assert pending["public_origin"] == active.public_origin
        assert pending["restart_required"]
        release.touch()
        wait = {"workspace_id": "first", "job_id": held, "timeout": 10}
        done = (await call("job_wait", wait)).structuredContent
        assert done["state"] == "done" and "survived" in done["output"]
        observed = home / "ingress-observed.jsonl"
        wait_until_sync(
            lambda: observed.exists() and observed.read_text().strip(),
            timeout=20,
            what="the next try of the program",
        )
        for line in observed.read_text().splitlines():
            args = json.loads(line)
            assert active.public_origin in args and "https://next.invalid" not in args
        endpoint.cli("restart")
        reapplied = endpoint.settled(
            lambda s: s["local_ready"]
            and s.get("instance_id") != pending["instance_id"]
        )
        assert reapplied["public_origin"] == "https://next.invalid"
        assert not reapplied["restart_required"]

    async def test_a_named_cloudflare_tunnel_gets_its_file_and_no_foreign_token(
        self, endpoint, tmp_path
    ):
        home = endpoint.home
        endpoint.start()
        tunnel_id = "f28d5968-1e07-4a79-8055-0c7e58f38341"
        credentials = tmp_path / "cloudflare-credentials.json"
        secret = base64.b64encode(b"x" * 32).decode()
        credentials.write_text(
            json.dumps(
                {
                    "TunnelID": tunnel_id,
                    "TunnelSecret": secret,
                    "AccountTag": "account",
                }
            )
        )
        (home / "tunnel").write_text(
            "import json,os,sys,time\nfrom pathlib import Path\n"
            "p = Path(sys.argv[sys.argv.index('--config') + 1])\n"
            "assert 'TUNNEL_TOKEN' not in os.environ\n"
            "assert 'TUNNEL_CRED_CONTENTS' not in os.environ\n"
            "Path('cloudflare-observed.json').write_text(p.read_text())\n"
            "time.sleep(60)\n"
        )
        port = _free_port()
        program = ("--mode", "cloudflare", "--cloudflared-bin", sys.executable)
        named = ("--cloudflare-tunnel-id", tunnel_id)
        configured = endpoint.set_up(
            *(*program, *named, "--cloudflare-credentials", credentials),
            *("--port", port, "--probe-proxy", "http://127.0.0.1:1"),
        )
        assert configured["restart_required"]
        assert configured["pending_changes"]["probe_proxy"]["running"] is None
        endpoint.cli("restart")
        running = endpoint.settled(
            lambda s: s["local_ready"] and s["tunnel"] == "cloudflare"
        )
        assert running["active"]["probe_proxy"] == "http://127.0.0.1:1"
        assert not running["public_ready"]
        observed = home / "cloudflare-observed.json"
        wait_until_sync(
            lambda: observed.exists() and observed.read_text(),
            what="the program to start",
        )
        generated = json.loads(observed.read_text())
        assert generated["ingress"][0] == {
            "hostname": "kt-mcp-test.invalid",
            "service": f"http://127.0.0.1:{port}",
        }
        assert secret not in str(running) + str(generated)


class TestMCPServer:
    async def test_authenticated_tools_and_job_lifecycle(self, tmp_path, capsys):
        secret = "a" * 43
        creature_path = tmp_path / "creature.json"
        creature_path.write_text(
            json.dumps(
                {
                    "name": "worker",
                    "input": {"type": "none"},
                    "output": {"type": "stdout"},
                    "tools": [],
                    "compact": {"enabled": False},
                }
            ),
            encoding="utf-8",
        )
        subagent_path = tmp_path / "subagent.json"
        subagent_path.write_text(
            json.dumps(
                {
                    "name": "writer",
                    "tools": ["write"],
                    "can_modify": True,
                }
            ),
            encoding="utf-8",
        )

        startup_plugin = tmp_path / "startup.py"
        startup_plugin.write_text(
            "import asyncio\n"
            "from kohakuterrarium.modules.plugin.base import BasePlugin\n"
            "class Startup(BasePlugin):\n"
            "    name = 'startup'\n"
            "    async def on_load(self, context):\n"
            "        self.root = context.working_dir\n"
            "        (self.root / 'startup-entered').touch()\n"
            "        try:\n"
            "            while not (self.root / 'startup-release').exists():\n"
            "                await asyncio.sleep(.01)\n"
            "        except asyncio.CancelledError:\n"
            "            (self.root / 'startup-cancelled').touch()\n"
            "            raise\n"
            "    async def on_unload(self):\n"
            "        (self.root / 'startup-unloaded').touch()\n"
        )
        blocked_path = tmp_path / "blocked.json"
        blocked_path.write_text(
            json.dumps(
                {
                    "name": "blocked",
                    "tools": [],
                    "plugins": [
                        {
                            "name": "startup",
                            "type": "custom",
                            "module": str(startup_plugin),
                            "class": "Startup",
                        }
                    ],
                }
            )
        )

        def provider(target):
            if target == "writer":
                return ScriptedLLM(
                    [
                        "[/write]\n@@path=delegated.txt\n@@content=via MCP\n[write/]",
                        "written via delegated tool",
                    ]
                )
            return ScriptedLLM(
                [
                    ScriptEntry(
                        "slow creature answer",
                        match="slow",
                        delay_per_chunk=0.1,
                        chunk_size=1,
                    ),
                    ScriptEntry("creature reply", match="hello"),
                ]
            )

        registry = WorkspaceRegistry(tmp_path / "workspaces.json")
        registry.add("main", tmp_path)
        registry.add("other", tmp_path)
        app = create_app(
            GlobalToolsConfig.model_validate(
                {
                    "delegation": {
                        "worker": {"kind": "creature", "config": str(creature_path)},
                        "writer": {"kind": "subagent", "config": str(subagent_path)},
                        "blocked": {"kind": "subagent", "config": str(blocked_path)},
                    },
                }
            ),
            secret=secret,
            port=8765,
            llm_factory=provider,
            registry=registry,
            base_dir=tmp_path,
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://127.0.0.1:8765"
            ) as http:
                for path in ("/mcp", "/mcp/wrong", "/", "/mcp/" + secret + "/"):
                    for method in ("GET", "POST", "DELETE"):
                        assert (await http.request(method, path)).status_code == 404
                assert (
                    await http.post(
                        "/mcp/" + secret, json={}, headers={"host": "evil.example"}
                    )
                ).status_code == 421
                assert (
                    await http.post(
                        "/mcp/" + secret,
                        json={},
                        headers={"origin": "https://evil.example"},
                    )
                ).status_code == 403
                async with streamable_http_client(
                    "http://127.0.0.1:8765/mcp/" + secret, http_client=http
                ) as (read, write, _):
                    async with ClientSession(read, write) as client:
                        await client.initialize()
                        tools = {t.name: t for t in (await client.list_tools()).tools}
                        assert len(tools) == 20
                        assert (
                            "run_in_background"
                            in tools["python"].inputSchema["properties"]
                        )
                        assert (
                            "run_in_background"
                            not in tools["read"].inputSchema["properties"]
                        )
                        assert (await client.call_tool("read", {})).isError

                        async def call(name, args):
                            result = await client.call_tool(
                                name, {"workspace_id": "main", **args}
                            )
                            return result, json.loads(result.content[0].text)

                        async def running_job():
                            """Id of the only running job, once there is one."""
                            deadline = time.monotonic() + 30
                            while True:
                                _, snapshot = await call("job_status", {})
                                active = [
                                    j["job_id"]
                                    for j in snapshot["jobs"]
                                    if j["state"] == "running"
                                ]
                                if active:
                                    (job_id,) = active
                                    return job_id
                                assert time.monotonic() < deadline, snapshot
                                await asyncio.sleep(0.01)

                        _, targets = await call("delegation_targets", {})
                        assert {t["name"] for t in targets["targets"]} == {
                            "worker",
                            "writer",
                            "blocked",
                        }
                        _, starting = await call(
                            "delegate", {"target": "blocked", "prompt": "task"}
                        )
                        try:
                            for _ in range(300):
                                if (tmp_path / "startup-entered").exists():
                                    break
                                await asyncio.sleep(0.01)
                            assert (tmp_path / "startup-entered").exists()
                            _, cancellation = await asyncio.wait_for(
                                call("job_cancel", {"job_id": starting["job_id"]}), 5
                            )
                            assert cancellation["cancelled"]
                            assert (tmp_path / "startup-cancelled").exists()
                            assert (tmp_path / "startup-unloaded").exists()
                            assert (
                                await call("job_status", {"job_id": starting["job_id"]})
                            )[1]["state"] == "cancelled"
                            assert not (
                                await call(
                                    "delegation_close",
                                    {"session_id": starting["session_id"]},
                                )
                            )[0].isError
                        finally:
                            (tmp_path / "startup-release").touch()
                        assert (
                            await call(
                                "delegate", {"target": "foreign", "prompt": "hello"}
                            )
                        )[0].isError
                        assert (
                            await client.call_tool(
                                "delegate",
                                {
                                    "target": "worker",
                                    "prompt": "hello",
                                    "model": "arbitrary",
                                    "workspace_id": "main",
                                },
                            )
                        ).isError
                        _, delegated = await call(
                            "delegate", {"target": "writer", "prompt": "write"}
                        )
                        _, written = await call(
                            "job_wait", {"job_id": delegated["job_id"]}
                        )
                        assert written["state"] == "done", written
                        for operation, field in (
                            ("job_cancel", "cancelled"),
                            ("job_promote", "promoted"),
                        ):
                            result, unchanged = await call(
                                operation, {"job_id": delegated["job_id"]}
                            )
                            assert not result.isError and unchanged[field] is False
                            assert (await call(operation, {"job_id": "nonexistent"}))[
                                0
                            ].isError
                        assert (tmp_path / "delegated.txt").read_text() == "via MCP"
                        _, messages = await call(
                            "delegation_history",
                            {
                                "session_id": delegated["session_id"],
                                "view": "conversation",
                            },
                        )
                        assert "delegated.txt" in json.dumps(messages)
                        _, creature = await call(
                            "delegate", {"target": "worker", "prompt": "slow"}
                        )
                        sid = creature["session_id"]
                        foreign = await client.call_tool(
                            "delegate",
                            {
                                "workspace_id": "other",
                                "target": "worker",
                                "session_id": sid,
                                "prompt": "hello",
                            },
                        )
                        assert (
                            foreign.isError
                            and "Unknown session" in foreign.structuredContent["error"]
                        )
                        busy, _ = await call(
                            "delegate",
                            {"target": "worker", "session_id": sid, "prompt": "hello"},
                        )
                        assert busy.isError
                        assert not (
                            await call(
                                "job_wait", {"job_id": creature["job_id"], "timeout": 0}
                            )
                        )[0].isError
                        _, cancelled = await call(
                            "job_cancel", {"job_id": creature["job_id"]}
                        )
                        assert cancelled["cancelled"]
                        queried, state = await call(
                            "job_status", {"job_id": creature["job_id"]}
                        )
                        assert not queried.isError and state["state"] == "cancelled"
                        _, resumed = await call(
                            "delegate",
                            {"target": "worker", "session_id": sid, "prompt": "hello"},
                        )
                        assert (await call("job_wait", {"job_id": resumed["job_id"]}))[
                            1
                        ]["state"] == "done"
                        assert capsys.readouterr().out == ""
                        _, listing = await call("delegation_sessions", {})
                        assert sid in {s["session_id"] for s in listing["sessions"]}
                        assert not (
                            await call("delegation_close", {"session_id": sid})
                        )[0].isError

                        (tmp_path / "note.txt").write_text("before", encoding="utf-8")
                        result, _ = await call(
                            "write", {"path": "note.txt", "content": "bad"}
                        )
                        assert result.isError
                        assert not (await call("read", {"path": "note.txt"}))[0].isError
                        assert not (
                            await call(
                                "edit",
                                {"path": "note.txt", "old": "before", "new": "after"},
                            )
                        )[0].isError
                        assert (tmp_path / "note.txt").read_text() == "after"
                        for index in range(2):
                            text = f"中文🙂{index}\nsecond\n"
                            path = f"contract-{index}.txt"
                            created, written = await call(
                                "write", {"path": path, "content": text}
                            )
                            assert not created.isError
                            assert (tmp_path / path).read_text(encoding="utf-8") == text
                            assert (
                                f", {(tmp_path / path).stat().st_size} bytes)"
                                in written["output"]
                            )
                            assert not (await call("read", {"path": path}))[0].isError
                            edited, _ = await call(
                                "edit",
                                {
                                    "path": path,
                                    "old": "second",
                                    "new": "third",
                                },
                            )
                            assert not edited.isError
                            assert (tmp_path / path).read_text(
                                encoding="utf-8"
                            ) == text.replace("second", "third")
                            expected = (tmp_path / path).read_bytes()
                            rolled_back, _ = await call(
                                "multi_edit",
                                {
                                    "path": path,
                                    "edits": [
                                        {"old": "third", "new": "fourth"},
                                        {"old": "missing", "new": "bad"},
                                    ],
                                },
                            )
                            assert rolled_back.isError
                            assert (tmp_path / path).read_bytes() == expected
                            edited, _ = await call(
                                "multi_edit",
                                {
                                    "path": path,
                                    "edits": [
                                        {"old": "third", "new": "fourth"},
                                        {"old": "fourth", "new": "FIFTH"},
                                    ],
                                },
                            )
                            assert not edited.isError
                            assert (tmp_path / path).read_text(
                                encoding="utf-8"
                            ) == text.replace("second", "FIFTH")
                        found, paths = await call(
                            "glob", {"pattern": "contract-*.txt", "limit": 1}
                        )
                        assert not found.isError
                        assert (
                            len(
                                [
                                    line
                                    for line in paths["output"].splitlines()
                                    if line.startswith("contract-")
                                ]
                            )
                            == 1
                        )
                        found, matches = await call(
                            "grep",
                            {
                                "pattern": "fifth",
                                "glob": "contract-*.txt",
                                "limit": 1,
                                "ignore_case": True,
                            },
                        )
                        assert not found.isError
                        assert (
                            len(
                                [
                                    line
                                    for line in matches["output"].splitlines()
                                    if ":2: FIFTH" in line
                                ]
                            )
                            == 1
                        )
                        (tmp_path / ".contract-hidden.txt").write_text(
                            "hidden", encoding="utf-8"
                        )
                        for include_hidden in (False, True):
                            found, listing = await call(
                                "tree", {"hidden": include_hidden}
                            )
                            assert not found.isError
                            assert (
                                ".contract-hidden.txt" in listing["output"]
                            ) == include_hidden
                        shell, shell_data = await call(
                            "bash", {"command": "echo MCP-SHELL"}
                        )
                        assert not shell.isError and "MCP-SHELL" in shell_data["output"]
                        _, bg = await call(
                            "python",
                            {
                                "code": "import time; time.sleep(.2); print('background done')",
                                "run_in_background": True,
                            },
                        )
                        assert bg["job_id"] and "job_wait" in bg["message"]
                        _, done = await call(
                            "job_wait", {"job_id": bg["job_id"], "timeout": 10}
                        )
                        assert (
                            done["state"] == "done"
                            and "background done" in done["output"]
                        )
                        _, bg = await call(
                            "python",
                            {
                                "code": "import time; time.sleep(30)",
                                "run_in_background": True,
                            },
                        )
                        assert (await call("job_cancel", {"job_id": bg["job_id"]}))[1][
                            "cancelled"
                        ]
                        for query in ("job_wait", "job_status"):
                            queried, cancelled = await call(
                                query, {"job_id": bg["job_id"]}
                            )
                            assert not queried.isError
                            assert cancelled["state"] == "cancelled"
                            assert (
                                cancelled["error"]
                                == "User manually interrupted this job."
                            )
                        failed, failure = await call(
                            "python",
                            {"code": "raise RuntimeError('expected job failure')"},
                        )
                        assert failed.isError and failure["exit_code"] != 0
                        for query in ("job_status", "job_wait"):
                            queried, snapshot = await call(
                                query, {"job_id": failure["job_id"]}
                            )
                            assert not queried.isError
                            assert snapshot["exit_code"] == failure["exit_code"]
                            assert "expected job failure" in snapshot["output"]
                            assert (await call(query, {"job_id": "nonexistent"}))[
                                0
                            ].isError
                        direct = asyncio.create_task(
                            call(
                                "python",
                                {
                                    "code": _held_code(
                                        "promoted.release", "print('promoted once')"
                                    )
                                },
                            )
                        )
                        job_id = await running_job()
                        assert (await call("job_promote", {"job_id": job_id}))[1][
                            "promoted"
                        ]
                        returned = (await direct)[1]
                        assert returned["job_id"] == job_id
                        assert "promoted once" not in json.dumps(returned)
                        (tmp_path / "promoted.release").touch()
                        assert (await call("job_wait", {"job_id": job_id}))[1][
                            "output"
                        ].count("promoted once") == 1
                        assert (await call("job_status", {"job_id": "other-instance"}))[
                            0
                        ].isError
                        # Cancel the HTTP request itself, then retrieve the job
                        # through the independent initialized SDK connection.
                        disconnected = asyncio.create_task(
                            http.post(
                                "/mcp/" + secret,
                                headers={
                                    "accept": "application/json, text/event-stream"
                                },
                                json={
                                    "jsonrpc": "2.0",
                                    "id": 1000,
                                    "method": "tools/call",
                                    "params": {
                                        "name": "python",
                                        "arguments": {
                                            "workspace_id": "main",
                                            "code": _held_code(
                                                "disconnected.release",
                                                "Path('disconnected.txt').write_text('once')",
                                            ),
                                        },
                                    },
                                },
                            )
                        )
                        job_id = await running_job()
                        disconnected.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await disconnected
                        (tmp_path / "disconnected.release").touch()
                        assert (await call("job_wait", {"job_id": job_id}))[1][
                            "state"
                        ] == "done"
                        assert (tmp_path / "disconnected.txt").read_text() == "once"

        # Recreate the process-lifetime state at the same authenticated URL.
        restarted = create_app(
            app.state.workspace_pool.config,
            secret=secret,
            port=8765,
            registry=registry,
            base_dir=tmp_path,
            llm_factory=provider,
        )
        async with restarted.router.lifespan_context(restarted):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(restarted)
            ) as http:
                async with streamable_http_client(
                    "http://127.0.0.1:8765/mcp/" + secret, http_client=http
                ) as (read, write, _):
                    async with ClientSession(read, write) as client:
                        await client.initialize()
                        missing = await client.call_tool(
                            "job_status", {"workspace_id": "main", "job_id": job_id}
                        )
                        assert (
                            missing.isError
                            and missing.structuredContent["error"] == "Unknown job"
                        )
                        stale_session = await client.call_tool(
                            "delegate",
                            {
                                "workspace_id": "main",
                                "target": "worker",
                                "session_id": sid,
                                "prompt": "hello",
                            },
                        )
                        assert (
                            stale_session.isError
                            and "Unknown session"
                            in stale_session.structuredContent["error"]
                        )
                        blocked = await client.call_tool(
                            "write",
                            {
                                "workspace_id": "main",
                                "path": "note.txt",
                                "content": "unread",
                            },
                        )
                        assert (
                            blocked.isError
                            and (tmp_path / "note.txt").read_text() == "after"
                        )
                        readback = await client.call_tool(
                            "read", {"workspace_id": "main", "path": "note.txt"}
                        )
                        assert (
                            not readback.isError
                            and "after" in readback.structuredContent["output"]
                        )
