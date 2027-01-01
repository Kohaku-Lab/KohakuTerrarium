"""Multi-node fat journey — one test, full user flow over the real HTTP API.

This is the ONE multi-node e2e journey.  It drives every user-facing
operation through the public HTTP / WebSocket interface a real user
hits in the browser:

  - browse sessions / catalogs
  - spawn creatures on workers via the dashboard's "new creature"
    modal (POST /api/sessions/active/creature with on_node)
  - open a chat WebSocket and stream multi-turn replies
  - open the runtime-graph endpoint (the graph editor's data source)
  - drag wires: creature → channel, channel → other-worker creature,
    creature → creature direct output
  - send a message INTO a channel and observe it reach the receiver
    (the actual cross-node message flow, not just topology mutations)
  - switch model on a worker creature
  - toggle plugins / patch scratchpad / read system prompt
  - get history / search memory
  - interrupt a turn
  - stop one creature; cluster stays up
  - mirror-writer logs are checked for "append failed" across the run

The journey uses a fail-accumulator (``_BugLog``) so a single run
surfaces EVERY bug present, not just the first.  No internal
state-injection: everything goes through the public interface.  If a
feature can't be exercised via the public interface that is itself a
bug — the journey will surface it.

Per ``tests/README.md`` rule 5: this is ONE fat function.  When
the journey doesn't reach far enough, ADD MORE OPERATIONS to it;
do NOT add more test functions.
"""

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from websockets.exceptions import ConnectionClosed

from tests.e2e.machines._lab_harness import (
    OP_TIMEOUT,
    RealLabHost,
    RealLabWorker,
    install_scripted_llm,
)
from kohakuterrarium.api.deps import get_service_legacy as get_service
from kohakuterrarium.looks import choice
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.studio.sessions.cluster import fold as cluster_fold
from kohakuterrarium.studio.sessions.search import search as memory_search
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptEntry

pytestmark = pytest.mark.timeout(900)

# Every request of the journey that is answered with an error, without the ids.
_REFUSED = [
    "404 GET /api/sessions/graph/creatures/root/history",
    "400 POST /api/sessions/topology/graph/creatures/bravo/wire",
    "400 PUT /api/sessions/graph/creatures/alpha/native-tool-options",
    "409 POST /api/sessions/graph/creatures/alpha/messages/0/edit",
    "404 POST /api/sessions/graph/creatures/alpha/tasks/nonexistent/stop",
    "400 POST /api/sessions/active/graph/creatures/alpha/look",
    "404 DELETE /api/sessions/active/agents/bravo",
    "404 DELETE /api/sessions/active/graph",
]


class _OfflineEmbedder(BaseEmbedder):
    """Deterministic token vectors for the journey's real search indexes."""

    dimensions = 64

    def encode(self, texts: list[str]) -> np.ndarray:
        rows = np.full((len(texts), self.dimensions), 0.01, dtype=np.float32)
        for row, text in zip(rows, texts):
            for token in text.lower().split():
                row[hashlib.sha256(token.encode()).digest()[0] % self.dimensions] += 1
            row /= np.linalg.norm(row)
        return rows


def _write_creature_config(
    root: Path,
    name: str,
    system_prompt: str,
    *,
    subagents: list[str] | None = None,
    extra_tools: list[str] | None = None,
    plugins: list[str] | None = None,
) -> Path:
    """Write a realistic on-disk creature config dir."""
    cdir = root / f"creature_{name}"
    cdir.mkdir(parents=True, exist_ok=True)
    text = (
        f"name: {name}\n"
        f"system_prompt: {system_prompt!r}\n"
        "llm_profile: openai/gpt-4-test\n"
        "model: gpt-4\n"
        "provider: openai\n"
        "tool_format: bracket\n"
        "input:\n  type: cli\n"
        "output:\n  type: stdout\n"
    )
    if extra_tools:
        text += "tools:\n"
        for tname in extra_tools:
            text += f"  - name: {tname}\n    type: builtin\n"
    if subagents:
        text += "subagents:\n"
        for sa in subagents:
            text += f"  - name: {sa}\n    type: builtin\n"
    if plugins:
        text += "plugins:\n" + "".join(f"  - name: {one}\n" for one in plugins)
    (cdir / "config.yaml").write_text(text, encoding="utf-8")
    return cdir


async def _teams(host) -> list[set[str]]:
    """The ids of the creatures of each session that the graph page draws."""
    drawn = await asyncio.wait_for(
        host.http.get("/api/runtime/graph"), timeout=OP_TIMEOUT
    )
    graphs = drawn.json()["graphs"]
    return [{one["creature_id"] for one in graph["creatures"]} for graph in graphs]


async def _drain_chat(ws, message: str, *, idle: float = 4.0, hard: float = 30.0):
    """Send one user turn over the chat WS; return all assistant text + activity.

    Returns a tuple ``(text, frames)`` where ``frames`` is every frame
    received during the turn (text_chunk, tool_start, tool_done,
    channel_message, subagent_*, idle, error, ....  Behavior asserts
    can then key on specific frame types.
    """
    # A refusal closes the socket by itself; what it said still waits to be read.
    with contextlib.suppress(ConnectionClosed):
        await ws.send(json.dumps({"type": "input", "content": message}))
    chunks: list[str] = []
    frames: list[dict] = []
    loop = asyncio.get_event_loop()
    deadline = loop.time() + hard
    while loop.time() < deadline:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=idle)
        except (asyncio.TimeoutError, ConnectionClosed):
            break
        try:
            frame = json.loads(raw)
        except (ValueError, TypeError):
            continue
        frames.append(frame)
        t = frame.get("type")
        if t in ("text", "text_chunk", "assistant"):
            chunks.append(str(frame.get("content", "")))
        elif t == "error":
            chunks.append(f"<ERROR:{frame.get('content')}>")
            break
        elif t == "idle" and chunks:
            break
    return "".join(chunks), frames


class _CapturingHandler(logging.Handler):
    """Captures every record emitted on the attached logger.

    The project's logger sets ``propagate=False`` on the
    ``kohakuterrarium`` root, so pytest's stock ``caplog`` doesn't see
    records emitted by ``kohakuterrarium.terrarium.wiring.output``. The
    journey attaches one of these directly to that logger to assert on
    B7's misleading "target unresolved" WARN.
    """

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:  # noqa: D401
        self.records.append(record)


class _BugLog:
    """Fail-accumulator for the fat journey.

    Every assertion goes through ``check`` so the journey runs to
    completion regardless of individual failures.  ``step(label)`` is
    a context manager wrapping each milestone so an UNCAUGHT
    exception inside one step (TypeError, KeyError, etc.) does NOT
    abort the rest — it's recorded with a traceback and the next step
    runs.  ``raise_if_any`` surfaces every bug in a single error.
    """

    def __init__(self) -> None:
        self.bugs: list[tuple[str, str]] = []

    def check(self, label: str, ok: bool, detail: str = "") -> bool:
        if not ok:
            self.bugs.append((label, detail))
        return ok

    def record(self, label: str, detail: str) -> None:
        self.bugs.append((label, detail))

    def record_exception(self, label: str, exc: BaseException) -> None:
        self.bugs.append(
            (label, f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}")
        )

    def step(self, label: str):
        bugs = self

        class _Ctx:
            async def __aenter__(self_inner):
                return None

            async def __aexit__(self_inner, exc_type, exc, tb):
                if exc is not None:
                    bugs.record_exception(label, exc)
                    return True  # swallow so the next step runs
                return False

        return _Ctx()

    def raise_if_any(self) -> None:
        if not self.bugs:
            return
        lines = ["Multi-node journey surfaced bugs:"]
        for i, (label, detail) in enumerate(self.bugs, 1):
            short = (detail.splitlines()[0] if detail else "").strip()
            lines.append(f"  {i:2d}. {label} :: {short}")
        if self.bugs and self.bugs[0][1] and "\n" in self.bugs[0][1]:
            lines.append("")
            lines.append("--- first failure detail ---")
            lines.append(self.bugs[0][1])
        raise AssertionError("\n".join(lines))


class TestMultinodeJourney:
    """ONE fat journey covering every multi-node feature through the
    public HTTP/WS interface, with deterministic LLM and embedding providers.
    """

    async def test_full_creature_session_on_inprocess_workers(
        self, tmp_path, monkeypatch, caplog
    ):
        # 0. environment & identity store
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "host-sessions"))
        monkeypatch.setattr(
            memory_search, "create_embedder", lambda _: _OfflineEmbedder()
        )
        # Multi-script holder — one shared list across host + every
        # worker's in-process scripted LLM.  Most entries are plain
        # strings; the *match-gated* entries fire the LLM-driven
        # send_channel tool call (step 29c) when the right user input
        # arrives.  The `match` filter lets entries appear in any
        # order without throwing off call-count.
        TOOL_CALL_SEND = (
            "[/send_channel]\n"
            "@@channel=ch1\n"
            "@@message=cross-node greeting from alpha\n"
            "[send_channel/]"
        )
        install_scripted_llm(
            monkeypatch,
            script=[
                # Pinned match-gated entries first so they are always
                # selectable regardless of call_count.
                ScriptEntry(response=TOOL_CALL_SEND, match="please ping bravo"),
                ScriptEntry(
                    response="bravo received the cross-node ping",
                    match="cross-node greeting",
                ),
                # bravo is wired LISTEN-only on ch1 after /connect (step 29b)
                # and sends there as a privileged creature.
                ScriptEntry(
                    response=(
                        "[/send_channel]\n"
                        "@@channel=ch1\n"
                        "@@message=bravo speaks unwired\n"
                        "[send_channel/]"
                    ),
                    match="bravo send unwired",
                ),
                # alpha sends with ``send_message`` on ch1 between step 27 (its
                # SEND wire is deleted) and step 29b (wired again).
                ScriptEntry(
                    response=(
                        "[/send_message]\n"
                        "@@channel=ch1\n"
                        "@@message=alpha speaks unwired\n"
                        "[send_message/]"
                    ),
                    match="alpha legacy send unwired",
                ),
                # LLM-driven privileged tool: alpha spawns charlie via
                # group_add_node when asked to.  Exercises tools_group_lifecycle
                # + topology mutations + creature_host factory.
                ScriptEntry(
                    response=(
                        "[/group_add_node]\n"
                        f"@@config_path={tmp_path}/creature_alpha\n"
                        "@@name=charlie\n"
                        "[group_add_node/]"
                    ),
                    match="please spawn charlie",
                ),
                # Privileged tool calls exercising more tools_group_*.
                ScriptEntry(
                    response="[/group_status]\n[group_status/]",
                    match="show graph status",
                ),
                ScriptEntry(
                    response=(
                        "[/group_send]\n@@to=bravo\n"
                        "@@message=direct word to bravo\n[group_send/]"
                    ),
                    match="write to bravo directly",
                ),
                ScriptEntry(
                    response=(
                        "[/group_channel]\n"
                        "@@action=add\n"
                        "@@name=privops\n"
                        "@@description=privileged-created channel\n"
                        "[group_channel/]"
                    ),
                    match="add a new channel called privops",
                ),
                ScriptEntry(
                    response=(
                        "[/group_wire]\n"
                        "@@action=add\n"
                        "@@from=alpha\n"
                        "@@to=charlie\n"
                        "[group_wire/]"
                    ),
                    match="wire alpha to charlie directly",
                ),
                # Alpha (privileged on w1) is asked to remove bravo, which
                # is privileged too and lives on w2: only the user may.
                ScriptEntry(
                    response=(
                        "[/group_remove_node]\n"
                        "@@creature_id=bravo\n"
                        "[group_remove_node/]"
                    ),
                    match="please remove bravo",
                ),
                # One entry per reply: each answers once in a creature's life.
                *(
                    ScriptEntry(response=f"team {n} here", match=f"to team {n}")
                    for n in ("one", "two")
                    for _ in range(3)
                ),
                # Generic filler responses for the many unscripted turns.
                ScriptEntry(response="all in sync", match="look whether all"),
                ScriptEntry(response="", match="is it awake", breaks=True),
                ScriptEntry(response="awake on w1", match="is it awake"),
                ScriptEntry(response="a1"),
                ScriptEntry(response="a2"),
                ScriptEntry(response="a3"),
                ScriptEntry(response="a4"),
                ScriptEntry(response="a5"),
                ScriptEntry(response="a6"),
                ScriptEntry(response="a7"),
                ScriptEntry(response="a8"),
                ScriptEntry(response="a9"),
                ScriptEntry(response="a10"),
                ScriptEntry(response="follow-up reply"),
                ScriptEntry(response="another reply"),
                ScriptEntry(response="third reply"),
                ScriptEntry(response="fourth reply"),
                ScriptEntry(response="fifth reply"),
                ScriptEntry(response="sixth reply"),
                ScriptEntry(response="seventh reply"),
                ScriptEntry(response="eighth reply"),
            ],
        )

        host_cfg = tmp_path / "kt-config"
        host_cfg.mkdir(parents=True, exist_ok=True)
        import yaml

        (host_cfg / "llm_profiles.yaml").write_text(
            yaml.safe_dump(
                {
                    "version": 3,
                    "presets": {
                        "openai": {
                            "tinypreset": {
                                "model": "fake-model",
                                "max_context": 4096,
                                "max_output": 256,
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        (host_cfg / "api_keys.yaml").write_text(
            yaml.safe_dump({"openai": "sk-test"}), encoding="utf-8"
        )
        monkeypatch.setenv("KT_CONFIG_DIR", str(host_cfg))

        # alpha registers ``send_message`` as well, which reaches the channels
        # of the graph by the same rule as ``send_channel``.
        cfg_alpha = _write_creature_config(
            tmp_path,
            "alpha",
            "You are alpha.",
            extra_tools=["send_message"],
            plugins=["browser"],
        )
        cfg_bravo = _write_creature_config(tmp_path, "bravo", "You are bravo.")
        bugs = _BugLog()

        async with RealLabHost(tmp_path) as host:
            refused: list[str] = []

            async def note_refusal(response) -> None:
                if response.status_code >= 400:
                    path = re.sub(r"_[0-9a-f]{8,}", "", response.request.url.path)
                    refused.append(
                        f"{response.status_code} {response.request.method} {path}"
                    )

            host.http.event_hooks["response"].append(note_refusal)
            async with (
                RealLabWorker(
                    "w1", host.lab_ws_url, tmp_path / "w1", drive_enabled=True
                ) as w1,
                RealLabWorker("w2", host.lab_ws_url, tmp_path / "w2") as w2,
            ):
                await host._wait_for(
                    lambda: {"w1", "w2"} <= set(host.host_engine.alive_clients()),
                    "both workers join",
                )

                # B7: attach a direct handler to the wiring logger so
                # the journey can observe ``"target unresolved"`` WARNs
                # emitted on the cross-node output-wire path
                # (``propagate=False`` on the kohakuterrarium root means
                # ``caplog`` would not see them).
                wiring_handler = _CapturingHandler()
                wiring_logger = logging.getLogger(
                    "kohakuterrarium.terrarium.wiring.output"
                )
                wiring_prior_level = wiring_logger.level
                wiring_logger.addHandler(wiring_handler)
                wiring_logger.setLevel(logging.DEBUG)
                host_cwd_snapshot = os.getcwd()
                try:
                    with caplog.at_level(
                        logging.WARNING, logger="kohakuterrarium.session.sync"
                    ):
                        await _drive_journey(
                            host,
                            w1,
                            w2,
                            cfg_alpha,
                            cfg_bravo,
                            tmp_path,
                            bugs,
                            wiring_handler=wiring_handler,
                            host_cwd=host_cwd_snapshot,
                        )
                finally:
                    wiring_logger.removeHandler(wiring_handler)
                    wiring_logger.setLevel(wiring_prior_level)

                # Cross-cutting invariant: no session-sync mirror append
                # failures anywhere across the multi-worker journey.
                mirror_fails = [
                    r
                    for r in caplog.records
                    if "session-sync mirror" in r.getMessage()
                    and "failed" in r.getMessage()
                ]
                if mirror_fails:
                    bugs.record(
                        "session-sync mirror append-failure log fired",
                        " | ".join(r.getMessage() for r in mirror_fails),
                    )

        bugs.check(
            "only the requests that must be refused are refused",
            sorted(refused) == sorted(_REFUSED),
            "\n".join(["unlike the list _REFUSED:", *refused]),
        )
        bugs.raise_if_any()


# ---------------------------------------------------------------------------
# The journey body — flat narrative.  Each marked step is what
# a user would actually click / type in the web UI; the inline
# behavior assertions are what they'd EXPECT to see (rendered
# state, streamed tokens, edges on the canvas, etc.).
# ---------------------------------------------------------------------------


async def _run(bugs: _BugLog, label: str, coro):
    """Run an awaitable step; record any uncaught exception against
    ``label`` without aborting the journey.  Returns the result on
    success, or ``None`` on failure (so callers can guard their
    subsequent state extraction)."""
    try:
        return await coro
    except Exception as exc:
        bugs.record_exception(label, exc)
        return None


async def _drive_journey(
    host,
    w1,
    w2,
    cfg_alpha,
    cfg_bravo,
    tmp_path,
    bugs: _BugLog,
    *,
    wiring_handler: _CapturingHandler | None = None,
    host_cwd: str | None = None,
):
    # === 0. user lands on dashboard - catalog + identity endpoints ===
    async with bugs.step("0 catalog pages load"):
        for path in [
            "/api/configs/creatures",
            "/api/configs/terrariums",
            "/api/catalog/builtins/tools",
            "/api/catalog/builtins/subagents",
            "/api/catalog/packages",
            "/api/catalog/skills",
            "/api/catalog/templates",
            "/api/configs/commands",
            "/api/metrics/snapshot",
            "/api/runtime/graph",
        ]:
            rr = await asyncio.wait_for(host.http.get(path), timeout=OP_TIMEOUT)
            bugs.check(f"0 GET {path} 200", rr.status_code == 200, rr.text[:200])
        nodes = (await host.http.get("/api/nodes")).json()["nodes"]
        bugs.check(
            "0 this computer and both workers are online",
            {(n["node_id"], n["status"]) for n in nodes}
            == {("_host", "online"), ("w1", "online"), ("w2", "online")},
            str(nodes),
        )
    async with bugs.step("0 settings: a model, a key and a preference are kept"):
        saved = await host.http.post(
            "/api/settings/profiles",
            json={"name": "test-profile", "model": "fake-model", "provider": "openai"},
        )
        bugs.check("0 save a model profile", saved.status_code == 200, saved.text)
        models = (await host.http.get("/api/configs/models")).json()
        bugs.check(
            "0 the model picker lists the presets",
            {"tinypreset", "test-profile"} <= {m["name"] for m in models},
            str(models)[:400],
        )
        # A key is saved on the machine that will use it.
        key = {"provider": "anthropic", "key": "sk-fake-test"}
        on_w1 = {"params": {"node": "w1"}}
        saved = await host.http.post("/api/settings/keys", json=key, **on_w1)
        bugs.check("0 save a key on w1", saved.status_code == 200, saved.text)
        listed = await host.http.get("/api/settings/keys", **on_w1)
        rows = {row["provider"]: row for row in listed.json()["providers"]}
        bugs.check(
            "0 w1 has the key and does not show it",
            rows["anthropic"]["has_key"] and "sk-fake-test" not in listed.text,
            listed.text[:400],
        )
        saved = await host.http.post(
            "/api/settings/ui-prefs", json={"values": {"theme": "dark"}}
        )
        prefs = (await host.http.get("/api/settings/ui-prefs")).json()["values"]
        bugs.check("0 a preference is kept", prefs.get("theme") == "dark", str(prefs))
        for tail in ("mcp", "backends", "drives", "default-model", "codex-status"):
            rr = await host.http.get(f"/api/settings/{tail}")
            bugs.check(f"0 GET /settings/{tail} 200", rr.status_code == 200, rr.text)

    # === 0b. the new-creature dialog names the working folder of the
    # machine the creature will run on.
    async with bugs.step("0b default working dir of a machine"):
        folders = {}
        for node in ("", "w1"):
            rr = await host.http.get(
                "/api/configs/server-info", params={"on_node": node} if node else {}
            )
            folders[node] = rr.json().get("cwd")
        bugs.check(
            "0b server-info names each machine's own folder",
            folders[""] == (host_cwd or os.getcwd())
            and folders["w1"] not in ("", None, folders[""]),
            str(folders),
        )

    # === 1. user opens the dashboard — sees the empty active list ===
    r = await _run(
        bugs,
        "1 dashboard sessions list",
        asyncio.wait_for(host.http.get("/api/sessions/active"), timeout=OP_TIMEOUT),
    )
    if r is not None:
        bugs.check(
            "1 dashboard sessions list returns 200",
            r.status_code == 200,
            f"{r.status_code} {r.text}",
        )
    # === 2. user picks a worker and creates a creature ============
    spawn_a = await asyncio.wait_for(
        host.http.post(
            "/api/sessions/active/creature",
            json={"config_path": str(cfg_alpha), "on_node": "w1"},
        ),
        timeout=OP_TIMEOUT * 4,
    )
    bugs.check(
        "2 spawn alpha on w1 returns 200",
        spawn_a.status_code == 200,
        f"{spawn_a.status_code} {spawn_a.text}\nw1 stderr: <inproc>",
    )
    if spawn_a.status_code != 200:
        return
    sa = spawn_a.json()
    graph_a = sa["session_id"]
    a_id = sa["creatures"][0]["creature_id"]
    _a_name = sa["creatures"][0]["name"]
    a_creature_dict = sa["creatures"][0]

    # Visible state on the spawn response — what the modal shows.
    bugs.check(
        "spawn response carries home_node='w1' (UI chip)",
        a_creature_dict.get("home_node") == "w1",
        f"home_node={a_creature_dict.get('home_node')!r}",
    )
    bugs.check(
        "spawn response carries resolved model name (UI model chip)",
        bool(a_creature_dict.get("model")),
        f"creature dict has no model: {a_creature_dict}",
    )

    # === 2c. B9 — a remote single-creature spawn must NOT report a
    # "root" placeholder anywhere in the session payload.  The frontend
    # treats ``instance.has_root`` as "address chat via literal 'root'",
    # which makes ``/ws/sessions/{sid}/creatures/root/chat`` the WS URL.
    # That URL only exists when the creature_id IS literally "root"
    # (recipe-defined ``root:`` keyword), never for a privileged
    # single-creature spawn on a worker.  ``has_root`` is a recipe
    # property, NOT a privileged-node property.
    async with bugs.step(
        "2c B9 remote spawn must not report has_root / root placeholder"
    ):
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/active/{graph_a}"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "B9: GET /api/sessions/active/{sid} returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        if rr.status_code == 200:
            sess = rr.json()
            sc = (sess.get("creatures") or [{}])[0]
            bugs.check(
                "B9: session payload has_root is False for a worker-spawn (no recipe)",
                sess.get("has_root") is False,
                f"has_root={sess.get('has_root')!r}; full={sess}",
            )
            bugs.check(
                "B9: session creatures[0].creature_id is the spawn's real cid",
                sc.get("creature_id") == a_id,
                f"creature_id={sc.get('creature_id')!r}, expected {a_id!r}",
            )
            bugs.check(
                "B9: session creatures[0].name is not the literal 'root'",
                sc.get("name") != "root",
                f"name={sc.get('name')!r}",
            )
        rr2 = await asyncio.wait_for(
            host.http.get(f"/api/sessions/active/{graph_a}/creatures"),
            timeout=OP_TIMEOUT,
        )
        if rr2.status_code == 200:
            roster = rr2.json() or []
            target = next(
                (c for c in roster if c.get("creature_id") == a_id),
                None,
            )
            bugs.check(
                "B9: /creatures listing includes the real cid (not 'root')",
                target is not None,
                f"roster cids={[c.get('creature_id') for c in roster]!r}",
            )
            if target is not None:
                bugs.check(
                    "B9: /creatures entry name is not the literal 'root'",
                    target.get("name") != "root",
                    f"name={target.get('name')!r}",
                )
        # There is no creature named "root" in this graph.
        rh_bad = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/root/history"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "B9: /creatures/root/history is 404 (no creature literally named 'root')",
            rh_bad.status_code == 404,
            f"status={rh_bad.status_code} body={rh_bad.text[:200]}",
        )
        rh_ok = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/history"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "B9: /creatures/{real_cid}/history is 200",
            rh_ok.status_code == 200,
            f"status={rh_ok.status_code} body={rh_ok.text[:200]}",
        )

    # === 3. user sees the creature in the active list ============
    async with bugs.step("3 active sessions list shape"):
        r = await asyncio.wait_for(
            host.http.get("/api/sessions/active"), timeout=OP_TIMEOUT
        )
        body = r.json() if r.status_code == 200 else []
        # The endpoint returns a raw list of session dicts — not a
        # {"sessions": [...]} envelope.  Accept either shape so the
        # test catches the bug only if the SESSION itself is missing.
        if isinstance(body, dict):
            listed = body.get("sessions") or []
        else:
            listed = body or []
        bugs.check(
            "3 active list now contains the spawned session",
            any(s.get("session_id") == graph_a for s in listed),
            f"active list: {body}",
        )

    # === 3a. B3 — GET /api/sessions/active/{sid} must carry the
    # creature's resolved ``model`` (and ``llm_name``).  This is what
    # the New-Creature modal / ModelSwitcher reads on tab open.
    async with bugs.step("3a B3 session GET carries resolved model on worker"):
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/active/{graph_a}"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "B3: GET /api/sessions/active/{sid} returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        if rr.status_code == 200:
            sess = rr.json()
            sess_creatures = sess.get("creatures") or []
            sess_creature = sess_creatures[0] if sess_creatures else {}
            bugs.check(
                "B3: session GET creature dict carries non-empty model field",
                bool(sess_creature.get("model")),
                f"creature dict: {sess_creature!r}",
            )
            bugs.check(
                "B3: session GET creature dict carries non-empty llm_name field",
                bool(sess_creature.get("llm_name")),
                f"creature dict: {sess_creature!r}",
            )
            bugs.check(
                "3a the page hears which screens a worker's creature has",
                sess_creature.get("screens") == ["browser"],
                f"creature dict: {sess_creature!r}",
            )
            model_str = str(sess_creature.get("model") or "")
            bugs.check(
                "B3: session GET creature model contains configured 'gpt-4'",
                "gpt-4" in model_str,
                f"model={model_str!r}; creature={sess_creature!r}",
            )

    # === 3b. S6-2 — worker-side switch_model paths that bypass the
    # host's /creatures/{cid}/model HTTP route (the /model slash
    # command, PluginContext.switch_model, compact-LLM swap) never
    # call update_remote_creature_model_meta. Sync read paths
    # (lifecycle.list_sessions, lifecycle.list_creatures, the legacy
    # GET /agents alias) then surface the stale identifier from the
    # cached ``_meta``. Drive the /model slash via the session-command
    # HTTP route (skips the host's /model HTTP shortcut so we exercise
    # the bypassing path), then assert the next read of
    # ``GET /api/sessions/active/{sid}/creatures`` reports the NEW
    # identifier (the lab-host's only registered switchable profile is
    # ``openai/tinypreset``).
    async with bugs.step("3b S6-2 worker-side /model slash propagates to host cache"):
        cmd = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/{graph_a}/creatures/{a_id}/command",
                json={"command": "model", "args": "openai/tinypreset"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "S6-2: /command model openai/tinypreset returns 200",
            cmd.status_code == 200,
            f"{cmd.status_code} {cmd.text[:300]}",
        )
        # Read the sync ``list_creatures`` path — this is the one the
        # host route /agents list and the per-session creatures listing
        # both go through. Before the S6-2 fix it returns the stale
        # ``llm_name`` cached at spawn time ("gpt-4" — the unresolved
        # config fallback). After the fix it folds in the live worker
        # identifier ("openai/tinypreset").
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/active/{graph_a}/creatures"),
            timeout=OP_TIMEOUT,
        )
        if rr.status_code == 200:
            payload = rr.json() or []
            target = next(
                (c for c in payload if c.get("creature_id") == a_id),
                {},
            )
            llm_name = str(target.get("llm_name") or "")
            bugs.check(
                "S6-2: list_creatures surfaces switched identifier after /model",
                "tinypreset" in llm_name,
                f"llm_name={llm_name!r}; creature={target!r}",
            )

    # === 4. user opens chat tab — WS chat ========================
    chat_url_a = f"/ws/sessions/{graph_a}/creatures/{a_id}/chat"
    async with host.api_ws(chat_url_a) as ws:
        text, _ = await _drain_chat(ws, "greet alpha")
    bugs.check(
        "4 chat WS first turn streams a reply",
        bool(text) and "ERROR:" not in text,
        f"reply={text!r}",
    )
    async with host.api_ws(chat_url_a) as ws:
        text2, _ = await _drain_chat(ws, "alpha second turn")
    bugs.check(
        "4 chat WS second turn streams a fresh reply",
        bool(text2) and "ERROR:" not in text2,
        f"reply={text2!r}",
    )

    # The model does not answer the worker's creature: the page is told, and
    # "Try now" reaches the worker.
    async with bugs.step("4a a wait for the model of a worker's creature"):
        async with host.api_ws(chat_url_a) as ws:
            await ws.send(json.dumps({"type": "input", "content": "is it awake"}))

            async def told(kind: str) -> dict:
                while (frame := json.loads(await ws.recv())).get("type") != kind:
                    pass
                return frame

            frame = await asyncio.wait_for(told("service_outage"), OP_TIMEOUT)
            waits = frame["outage"] or {}
            path = f"/api/sessions/{graph_a}/creatures/{a_id}/outage"
            pressed = await host.http.post(path, json={})
            frame = await asyncio.wait_for(told("service_outage"), OP_TIMEOUT)
            text = await asyncio.wait_for(told("text"), OP_TIMEOUT)
        bugs.check(
            "4a the wait is told, ended from the page, and the answer comes",
            (waits.get("try"), waits.get("of")) == (1, 20)
            and pressed.json() == {"waited": True}
            and frame["outage"] is None
            and "awake" in text["content"],
            f"{waits} {pressed.text} {frame} {text}",
        )

    # === 5. user opens graph editor — runtime-graph snapshot =====
    snap = await asyncio.wait_for(
        host.http.get("/api/runtime/graph"), timeout=OP_TIMEOUT
    )
    bugs.check(
        "5 runtime-graph snapshot 200",
        snap.status_code == 200,
        f"{snap.status_code} {snap.text}",
    )
    graphs = snap.json().get("graphs", []) if snap.status_code == 200 else []
    a_graph = next((g for g in graphs if g.get("graph_id") == graph_a), None)
    bugs.check(
        "5 alpha's graph present in snapshot",
        a_graph is not None,
        f"snapshot graphs: {[g.get('graph_id') for g in graphs]}",
    )
    if a_graph:
        bugs.check(
            "snapshot graph reports worker node_id (not _host)",
            a_graph.get("node_id") == "w1",
            f"node_id={a_graph.get('node_id')!r}",
        )
        cdicts = a_graph.get("creatures", []) or []
        for c in cdicts:
            if c.get("creature_id") == a_id:
                bugs.check(
                    "snapshot creature.home_node = worker",
                    c.get("home_node") == "w1",
                    f"home_node={c.get('home_node')!r}; full creature dict: {c}",
                )

    # === 6. user spawns a second creature on the OTHER worker ====
    spawn_b = await asyncio.wait_for(
        host.http.post(
            "/api/sessions/active/creature",
            json={"config_path": str(cfg_bravo), "on_node": "w2"},
        ),
        timeout=OP_TIMEOUT * 4,
    )
    bugs.check(
        "6 spawn bravo on w2 returns 200",
        spawn_b.status_code == 200,
        f"{spawn_b.status_code} {spawn_b.text}",
    )
    if spawn_b.status_code != 200:
        bugs.raise_if_any()
        return
    sb = spawn_b.json()
    graph_b = sb["session_id"]
    b_id = sb["creatures"][0]["creature_id"]
    b_name = sb["creatures"][0]["name"]

    # === 7. user creates a channel in alpha's graph ==============
    r = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/topology/{graph_a}/channels",
            json={"name": "ch1"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "7 add channel ch1 on alpha's graph 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )

    # === 8. user drags alpha → ch1 (send) ========================
    r = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/topology/{graph_a}/creatures/{a_id}/wire",
            json={"channel": "ch1", "direction": "send"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "8 wire alpha → ch1 (send) 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )

    # === 9. user drags ch1 → bravo (cross-node listen) ===========
    foreign_wire = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/topology/{graph_b}/creatures/{b_id}/wire",
            json={"channel": "ch1", "direction": "listen"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "9 disconnected graph cannot resolve a foreign channel name",
        foreign_wire.status_code == 400
        and foreign_wire.json()["detail"]
        == f"channel 'ch1' not in session {graph_b!r}",
        f"{foreign_wire.status_code} {foreign_wire.text}",
    )
    # Connect exact endpoints before wiring inside the resulting logical graph.
    # The page has alpha's chat open: it is told to come back, for bravo too.
    async with host.api_ws(chat_url_a) as page:
        connected = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{graph_a}/connect",
                json={"sender": a_id, "receiver": b_id, "channel": "ch1"},
            ),
            timeout=OP_TIMEOUT,
        )
        # Written before the page knows: it sends that again once it came back.
        early = {"type": "input", "content": "hi", "event_id": "early"}
        answers = []
        try:
            await page.send(json.dumps({**early, "target": b_name}))
            async with asyncio.timeout(OP_TIMEOUT):
                async for frame in page:
                    answers.append(json.loads(frame))
        except (asyncio.TimeoutError, ConnectionClosed):
            pass
    bugs.check(
        "9 what is written to the part that has just come is not refused",
        not [one for one in answers if one.get("type") == "error"],
        str(answers),
    )
    bugs.check(
        "9 an open chat is told that the session got a part on another machine",
        (page.close_code, page.close_reason) == (1012, "team changed"),
        f"{page.close_code} {page.close_reason!r}",
    )
    bugs.check(
        "9 explicit cross-node connection succeeds",
        connected.status_code == 200,
        f"{connected.status_code} {connected.text}",
    )
    r = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/topology/{graph_b}/creatures/{b_id}/wire",
            json={"channel": "ch1", "direction": "listen"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "9 cross-node wire ch1 → bravo (listen) 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}\nw2 stderr: <inproc>",
    )

    # === 9a. CF-3 — send to cluster channel via primary sid ======
    # After cross-node wire, ch1 is replicated on BOTH worker engines
    # (alpha's graph + bravo's graph). The user POSTs to the cluster
    # primary sid (lex-smallest member). ``send_to_channel`` must
    # route via ``service.send_channel_message`` so the call lands on
    # the worker hosting the primary's graph. Behavior assert: HTTP
    # returns 200 AND the message lands in the channel's history.
    async with bugs.step("9a CF-3 send via cluster primary sid lands in history"):
        svc = get_service()
        primary_sid = cluster_fold.sid_to_primary(svc).get(graph_a, graph_a)
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{primary_sid}/channels/ch1/send",
                json={"content": "cluster send via host", "sender": "test"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "CF-3: POST /topology/{primary}/channels/ch1/send returns 200",
            rr.status_code == 200,
            f"primary_sid={primary_sid!r}; {rr.status_code} {rr.text}",
        )
        # service.list_channels must include ch1 on the primary sid —
        # cluster member channels are replicated across workers.
        ch_list = await svc.list_channels(primary_sid)
        ch_names = {c.name for c in ch_list}
        bugs.check(
            "CF-3: service.list_channels(primary_sid) includes ch1",
            "ch1" in ch_names,
            f"primary_sid={primary_sid!r}; channels={ch_names!r}",
        )
        # Verify the message reached at least one cluster member's
        # channel history — the send_to_channel routing is correct
        # iff the worker that actually owns the primary's graph
        # received and recorded the message.
        found = False
        for member_sid in sorted(
            cluster_fold.cluster_groups(svc).get(primary_sid, {primary_sid})
        ):
            try:
                hist = await svc.channel_history(member_sid, "ch1")
            except KeyError:
                continue
            for m in hist:
                if isinstance(m, dict) and m.get("content") == "cluster send via host":
                    found = True
                    break
            if found:
                break
        bugs.check(
            "CF-3: cluster channel history records the sent message",
            found,
            f"primary_sid={primary_sid!r}; no history entry matched content",
        )
        # bravo reads it on the other machine and answers in its own chat.
        url = f"/api/sessions/{primary_sid}/creatures/ch:ch1/history"
        names: list = []
        for _ in range(300):
            page = (await host.http.get(url)).json()
            names = [
                row.get("answered_by")
                for row in page.get("messages", [])
                if row["content"] == "cluster send via host"
            ]
            if names == [["bravo"]]:
                break
            await asyncio.sleep(0.1)
        bugs.check(
            "the page of a cluster channel names who answered in their own chat",
            names == [["bravo"]],
            f"answered_by of the message: {names}",
        )

    # === 10. user refreshes graph editor — sees ONE cluster ======
    snap = await asyncio.wait_for(
        host.http.get("/api/runtime/graph"), timeout=OP_TIMEOUT
    )
    if snap.status_code == 200:
        graphs = snap.json().get("graphs", [])
        # Cluster fold: both creatures should appear in ONE snapshot graph.
        cluster = next(
            (
                g
                for g in graphs
                if {a_id, b_id}
                <= {c.get("creature_id") for c in (g.get("creatures") or [])}
            ),
            None,
        )
        bugs.check(
            "cluster fold — alpha+bravo in ONE graph entry after wire",
            cluster is not None,
            f"snapshot graphs: {[g.get('graph_id') for g in graphs]}",
        )
        if cluster:
            by_id = {c["creature_id"]: c for c in cluster.get("creatures", [])}
            a_c = by_id.get(a_id, {})
            b_c = by_id.get(b_id, {})
            bugs.check(
                "alpha home_node in cluster = w1",
                a_c.get("home_node") == "w1",
                f"alpha home_node={a_c.get('home_node')!r}",
            )
            bugs.check(
                "bravo home_node in cluster = w2",
                b_c.get("home_node") == "w2",
                f"bravo home_node={b_c.get('home_node')!r}",
            )
            bugs.check(
                "wire shows in alpha.send_channels",
                "ch1" in (a_c.get("send_channels") or []),
                f"alpha dict: {a_c}",
            )
            bugs.check(
                "wire shows in bravo.listen_channels",
                "ch1" in (b_c.get("listen_channels") or []),
                f"bravo dict: {b_c}",
            )
            members = {
                (m.get("node_id"), m.get("graph_id"))
                for m in (cluster.get("members") or [])
            }
            bugs.check(
                "10 cluster members = {(w1, graph_a), (w2, graph_b)}",
                ("w1", graph_a) in members and ("w2", graph_b) in members,
                f"members={members}",
            )

    # === 10a. B1 — cluster MUST surface as ONE session at the
    # sessions layer too, not just at the runtime-graph snapshot.
    # Standalone-mode invariant: after a cross-node connect, the
    # session-coordinator fuses the two SessionStores into one;
    # ``GET /api/sessions/active`` then returns a SINGLE listing
    # whose ``creatures`` covers both members.
    async with bugs.step("10a B1 cluster folds to single session listing"):
        rr = await asyncio.wait_for(
            host.http.get("/api/sessions/active"), timeout=OP_TIMEOUT
        )
        bugs.check(
            "B1: list active sessions returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        if rr.status_code == 200:
            listings = rr.json()
            if isinstance(listings, dict):
                listings = listings.get("sessions") or []
            cluster_entries = 0
            fold_sid: str | None = None
            fold_cids: set[str] = set()
            for entry in listings or []:
                sid = entry.get("session_id") if isinstance(entry, dict) else None
                if not sid:
                    continue
                rf = await asyncio.wait_for(
                    host.http.get(f"/api/sessions/active/{sid}"), timeout=OP_TIMEOUT
                )
                if rf.status_code != 200:
                    continue
                cr = rf.json().get("creatures", []) or []
                cids = {
                    c.get("creature_id") or c.get("agent_id")
                    for c in cr
                    if isinstance(c, dict)
                }
                if {a_id, b_id} <= cids:
                    cluster_entries += 1
                    fold_sid = fold_sid or sid
                    fold_cids = fold_cids or cids
            bugs.check(
                "B1: exactly ONE folded session listing covers both creatures",
                cluster_entries == 1,
                f"cluster_entries={cluster_entries}; listings={listings!r}",
            )
            bugs.check(
                "B1: folded session contains both alpha and bravo creature ids",
                {a_id, b_id} <= fold_cids,
                f"fold_sid={fold_sid!r}; fold_cids={fold_cids!r}",
            )
            # B10: the cluster-fold session payload must also list the
            # cross-node channel(s) — frontend's "X creatures and Y
            # channels" overview reads `instance.channels.length`.
            # Standalone single-graph payloads carry the live channel
            # registry; cluster-folded multi-node payloads must union
            # channels across cluster members the same way the runtime-
            # graph snapshot does (multi_node_cluster.fold_clusters).
            if fold_sid:
                rr_f = await asyncio.wait_for(
                    host.http.get(f"/api/sessions/active/{fold_sid}"),
                    timeout=OP_TIMEOUT,
                )
                if rr_f.status_code == 200:
                    body = rr_f.json()
                    fold_channels = body.get("channels") or []
                    ch_names = {
                        c.get("name") for c in fold_channels if isinstance(c, dict)
                    }
                    bugs.check(
                        "B10: cluster-fold session lists cross-node channel ch1",
                        "ch1" in ch_names,
                        f"channels={fold_channels!r}",
                    )

    # === 10b. S6-1 — non-primary sid resolves the WHOLE cluster ====
    # When the frontend opens the cluster via bravo's session_id (the
    # non-primary member, NOT the lex-smallest cluster id), the unified
    # session getter must still return the unioned cluster Session —
    # both alpha + bravo creatures — not just bravo's single-creature
    # listing. Otherwise tabs opened from bravo's rail entry render only
    # bravo and the multi-site channel chat is invisible.
    async with bugs.step("10b S6-1 GET non-primary sid returns folded cluster"):
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/active/{graph_b}"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "S6-1: GET /sessions/active/{graph_b} returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        if rr.status_code == 200:
            payload = rr.json()
            non_primary_cids = {
                c.get("creature_id") or c.get("agent_id")
                for c in (payload.get("creatures") or [])
                if isinstance(c, dict)
            }
            bugs.check(
                "S6-1: non-primary cluster sid returns BOTH alpha+bravo creatures",
                {a_id, b_id} <= non_primary_cids,
                f"graph_b={graph_b!r}; creatures={non_primary_cids!r}",
            )

    # === 11. user types — message flows through cross-node channel
    # The behavior the user EXPECTS: alpha emits → ch1 → bravo's
    # input queue receives a channel-trigger; bravo's next turn sees
    # it.  Drive via the dedicated channel-send route (matches the
    # "user types in channel chat" pattern in the UI).
    r = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/topology/{graph_a}/channels/ch1/send",
            json={"content": "broadcast hello", "sender": "user"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "channel /send endpoint works for cross-node channel",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )

    # === 11b. CF-4 — channel info unions history across cluster sides ==
    # After cluster wire, ``ch1`` is replicated on BOTH worker engines.
    # A send routed to graph_a lands in worker-1's channel object; a
    # send routed to graph_b lands in worker-2's.  The unified topology
    # GET ``/channels/ch1`` on the cluster primary MUST return BOTH
    # messages — otherwise the channel-chat panel shows only one half
    # of the conversation depending on which side last sent.
    async with bugs.step("11b CF-4 channel history unions both cluster sides"):
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{graph_b}/channels/ch1/send",
                json={
                    "content": "cf4-from-bravo-side",
                    "sender": "user",
                },
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "CF-4 precondition: send via graph_b (worker-2) returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        rch = await asyncio.wait_for(
            host.http.get(f"/api/sessions/topology/{graph_a}/channels/ch1"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "CF-4: GET cluster-primary /channels/ch1 returns 200",
            rch.status_code == 200,
            f"{rch.status_code} {rch.text[:300]}",
        )
        ch_history_union: list = []
        if rch.status_code == 200:
            body = rch.json()
            ch_history_union = body.get("history") or body.get("messages") or []
        joined_union = " ".join(
            str(m.get("content", "")) for m in ch_history_union if isinstance(m, dict)
        )
        # Both sides' messages must be visible from the primary sid GET.
        # "broadcast hello" was sent via graph_a (worker-1) in step 11;
        # "cf4-from-bravo-side" was just sent via graph_b (worker-2).
        bugs.check(
            "CF-4: cluster channel history includes worker-1 side message",
            "broadcast hello" in joined_union,
            f"history={ch_history_union!r}",
        )
        bugs.check(
            "CF-4: cluster channel history includes worker-2 side message",
            "cf4-from-bravo-side" in joined_union,
            f"history={ch_history_union!r}",
        )
        # Same union must be visible from the NON-primary sid too —
        # the topology route mounts the same service, so a GET on
        # graph_b should return the same cluster-wide union.
        rch_b = await asyncio.wait_for(
            host.http.get(f"/api/sessions/topology/{graph_b}/channels/ch1"),
            timeout=OP_TIMEOUT,
        )
        if rch_b.status_code == 200:
            body_b = rch_b.json()
            history_b = body_b.get("history") or body_b.get("messages") or []
            joined_b = " ".join(
                str(m.get("content", "")) for m in history_b if isinstance(m, dict)
            )
            bugs.check(
                "CF-4: non-primary sid sees the SAME unioned cluster history",
                "broadcast hello" in joined_b and "cf4-from-bravo-side" in joined_b,
                f"history={history_b!r}",
            )

    # === 11c. CF-2 — chat WS surfaces channel history from BOTH workers ==
    # After 11 + 11b, ch1 holds messages on BOTH worker engines: a "broadcast
    # hello" sent via worker-1 (graph_a) AND "cf4-from-bravo-side" sent via
    # worker-2 (graph_b).  The chat WS is bound to alpha on worker-1; the
    # multiplexer opens one attach upstream per cluster member worker, so
    # BOTH workers' ``terrarium_attach`` adapters emit their replica's
    # channel history into the same client WS.
    async with bugs.step("11c CF-2 chat WS sees channel history from BOTH workers"):
        cf2_channel_contents: list[str] = []
        async with host.api_ws(chat_url_a) as ws:
            loop = asyncio.get_event_loop()
            deadline = loop.time() + OP_TIMEOUT
            while loop.time() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=3.0)
                except asyncio.TimeoutError:
                    break
                try:
                    frame = json.loads(raw)
                except (ValueError, TypeError):
                    continue
                if (
                    frame.get("type") == "channel_message"
                    and frame.get("channel") == "ch1"
                ):
                    cf2_channel_contents.append(str(frame.get("content", "")))
        joined = " | ".join(cf2_channel_contents)
        bugs.check(
            "CF-2: chat WS history surfaces worker-1 side channel message",
            "broadcast hello" in joined,
            f"channel_contents={cf2_channel_contents!r}",
        )
        bugs.check(
            "CF-2: chat WS history surfaces worker-2 side channel message",
            "cf4-from-bravo-side" in joined,
            f"channel_contents={cf2_channel_contents!r}",
        )

    # === 12. user keeps chatting — worker still responsive =======
    # The worker still answers after the wire operations: chat with alpha again.
    try:
        async with host.api_ws(chat_url_a) as ws:
            text, _ = await asyncio.wait_for(
                _drain_chat(ws, "alpha post-wire"), timeout=OP_TIMEOUT * 2
            )
    except asyncio.TimeoutError:
        bugs.record(
            "alpha chat hung after wire ops (WS TimeoutError)",
            f"w1 stderr: <inproc>",
        )
        text = ""
    bugs.check(
        "alpha worker responsive (chat returns SOME reply)",
        bool(text) and "ERROR:" not in text,
        f"reply={text!r}",
    )

    # === 13. user chats with bravo via the cluster's primary id ==
    # Each creature of the cluster is reached through its own route.
    chat_url_b_byname = f"/ws/sessions/{graph_a}/creatures/{b_name}/chat"
    try:
        async with host.api_ws(chat_url_b_byname) as ws:
            text, _ = await asyncio.wait_for(
                _drain_chat(ws, "greet bravo"), timeout=OP_TIMEOUT * 2
            )
    except asyncio.TimeoutError:
        bugs.record(
            "cluster chat to bravo by name hung",
            f"w2 stderr: <inproc>",
        )
        text = ""
    bugs.check(
        "bravo reachable via cluster-primary graph_id by name",
        bool(text) and "ERROR:" not in text,
        f"reply={text!r}",
    )
    # And by creature_id on bravo's own graph (the canonical URL).
    chat_url_b = f"/ws/sessions/{graph_b}/creatures/{b_id}/chat"
    try:
        async with host.api_ws(chat_url_b) as ws:
            text_b, _ = await asyncio.wait_for(
                _drain_chat(ws, "bravo direct"), timeout=OP_TIMEOUT * 2
            )
    except asyncio.TimeoutError:
        bugs.record(
            "13 bravo direct chat hung",
            f"w2 stderr: <inproc>",
        )
        text_b = ""
    bugs.check(
        "13 bravo reachable on its own session+id (canonical URL)",
        bool(text_b) and "ERROR:" not in text_b,
        f"reply={text_b!r}",
    )

    # === 13b. B11 — cross-worker chat-routing on cluster session ===
    # User opens chat tab keyed to alpha's URL (host's WS proxies to w1)
    # but types in a sub-tab targeting bravo (lives on w2). The receive
    # loop's per-frame ``target`` field MUST route the input to bravo on
    # the OTHER worker.
    async with bugs.step("13b B11 cross-worker target= routes to other worker"):
        cross_err_frames: list[str] = []
        cross_user_inputs: list[str] = []
        async with host.api_ws(chat_url_a) as ws:
            payload = json.dumps(
                {
                    "type": "input",
                    "content": "hello bravo from cross-worker",
                    "target": b_name,
                }
            )
            await ws.send(payload)
            loop = asyncio.get_event_loop()
            deadline = loop.time() + OP_TIMEOUT * 2
            while loop.time() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=4.0)
                except asyncio.TimeoutError:
                    break
                try:
                    frame = json.loads(raw)
                except (ValueError, TypeError):
                    continue
                t = frame.get("type")
                if t == "error":
                    cross_err_frames.append(str(frame.get("content", "")))
                if t == "user_input" and frame.get("source") == b_name:
                    cross_user_inputs.append(str(frame.get("content", "")))
                if t == "idle":
                    break
        bugs.check(
            "B11: cross-worker target= produces NO 'not found in this session' error",
            not any("not found in this session" in s for s in cross_err_frames),
            f"errors={cross_err_frames!r}",
        )
        # Verify bravo (on w2) actually received the input — observe via
        # bravo's history endpoint.
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_b}/creatures/{b_id}/history"),
            timeout=OP_TIMEOUT,
        )
        joined_b = ""
        if rr.status_code == 200:
            hbody = rr.json()
            messages = hbody.get("messages") or hbody.get("events") or []
            joined_b = " ".join(
                str(m.get("content", "")) for m in messages if isinstance(m, dict)
            )
        bugs.check(
            "B11: bravo on w2 received the cross-worker user input",
            "hello bravo from cross-worker" in joined_b,
            f"bravo history joined={joined_b[:600]!r}; "
            f"cross_user_inputs={cross_user_inputs!r}",
        )

    # === 14. user adds a SECOND channel after cluster setup ======
    # The frontend uses the cluster's primary graph_id for it.
    r = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/topology/{graph_a}/channels",
            json={"name": "ch2"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "14 add ch2 on cluster primary 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )
    r = await asyncio.wait_for(
        host.http.post(
            # Frontend posts the cluster primary id, not bravo's actual graph_id.
            f"/api/sessions/topology/{graph_a}/creatures/{b_id}/wire",
            json={"channel": "ch2", "direction": "send"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "wire bravo → ch2 using cluster primary graph_id",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )

    # === 15. user drags creature → creature direct output wire ===
    r = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/wiring/{graph_b}/creatures/{b_id}/outputs",
            json={
                "to": a_id,
                "with_content": True,
                "prompt_format": "simple",
                "allow_self_trigger": False,
            },
        ),
        timeout=OP_TIMEOUT * 2,
    )
    bugs.check(
        "cross-node direct output wire (bravo → alpha) 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}\nw2 stderr: <inproc>",
    )

    # === 16. user picks a new model on alpha ====================
    r = await asyncio.wait_for(
        host.http.post(
            f"/api/sessions/{graph_a}/creatures/{a_id}/model",
            json={"model": "openai/tinypreset"},
        ),
        timeout=OP_TIMEOUT * 2,
    )
    bugs.check(
        "16 model switch on worker creature 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )
    switched_to = ""
    if r.status_code == 200:
        try:
            switched_to = r.json().get("model", "") or ""
        except (ValueError, TypeError):
            switched_to = ""

    # === 16a. B4 — after switch_model, simulate the chat tab being
    # closed and re-opened.  The frontend's tab-restore path runs
    # ``useInstancesStore.fetchOne(id)`` → ``GET /api/sessions/active/{id}``.
    # The response's ``creatures[0].model`` / ``llm_name`` is what
    # ``ModelSwitcher.vue`` reads into ``currentModel``; if empty the
    # picker shows "No model".
    async with bugs.step("16a B4 model survives tab-reopen GET on worker"):
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/active/{graph_a}"),
            timeout=OP_TIMEOUT * 2,
        )
        bugs.check(
            "B4: tab-reopen GET /api/sessions/active/{sid} returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        if rr.status_code == 200:
            body = rr.json()
            crs = body.get("creatures") or []
            # Folded cluster sessions contain both alpha + bravo — look
            # up ALPHA explicitly (the creature we switched), not crs[0]
            # (which depends on cluster-fold ordering).
            alpha_dict = next(
                (c for c in crs if (c.get("creature_id") or c.get("agent_id")) == a_id),
                {},
            )
            reopen_model = alpha_dict.get("model", "") or ""
            reopen_llm_name = alpha_dict.get("llm_name", "") or ""
            bugs.check(
                "B4: tab-reopen GET surfaces non-empty model/llm_name",
                bool(reopen_model or reopen_llm_name),
                f"alpha_dict={alpha_dict!r}; switched_to={switched_to!r}; crs={crs!r}",
            )
            if switched_to:
                bugs.check(
                    "B4: tab-reopen GET surfaces the user's switched model",
                    switched_to in reopen_model or switched_to in reopen_llm_name,
                    f"alpha_dict={alpha_dict!r}; switched_to={switched_to!r}",
                )

    # === 17. user opens plugin pane — list + toggle =============
    pl = await asyncio.wait_for(
        host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/plugins"),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "17 list plugins on worker creature 200",
        pl.status_code == 200,
        f"{pl.status_code} {pl.text}",
    )
    if pl.status_code == 200:
        body = pl.json()
        plugins = body if isinstance(body, list) else body.get("plugins", [])
        if plugins:
            name = plugins[0]["name"]
            on = await asyncio.wait_for(
                host.http.post(
                    f"/api/sessions/{graph_a}/creatures/{a_id}/plugins/{name}/toggle",
                    json={"enabled": True},
                ),
                timeout=OP_TIMEOUT,
            )
            bugs.check(
                f"17 toggle plugin {name!r} on 200",
                on.status_code == 200,
                f"{on.status_code} {on.text}",
            )

    # === 18. user patches scratchpad =============================
    r = await asyncio.wait_for(
        host.http.patch(
            f"/api/sessions/{graph_a}/creatures/{a_id}/scratchpad",
            json={"updates": {"focus": "navigation", "phase": "cruise"}},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "18 patch scratchpad on worker 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )
    r = await asyncio.wait_for(
        host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/scratchpad"),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "18 get scratchpad on worker 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )

    # === 19. user reads working dir / system prompt =============
    r = await asyncio.wait_for(
        host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/working-dir"),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "19 GET working-dir on worker 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )
    r = await asyncio.wait_for(
        host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/system-prompt"),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "19 GET system-prompt on worker 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )

    # === 20. user interrupts alpha mid-turn ======================
    r = await asyncio.wait_for(
        host.http.post(f"/api/sessions/{graph_a}/creatures/{a_id}/interrupt"),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "20 interrupt on worker 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )

    # === 21. user opens history pane ============================
    r = await asyncio.wait_for(
        host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/history"),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "21 history endpoint 200",
        r.status_code == 200,
        f"{r.status_code} {r.text}",
    )
    if r.status_code == 200:
        body = r.json()
        bugs.check(
            "21 history carries recorded events/messages",
            bool(body.get("messages") or body.get("events")),
            f"history body: {str(body)[:400]}",
        )

    # === 22. user opens search pane =============================
    r = await asyncio.wait_for(
        host.http.post(f"/api/sessions/{graph_a}/search/prepare", params={"wait": 20}),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "22 the whole history is made ready to search",
        r.status_code == 200 and r.json() == {},
        f"{r.status_code} {r.text[:400]}",
    )
    r = await asyncio.wait_for(
        host.http.get(
            f"/api/sessions/{graph_a}/search",
            params={"q": "greet"},
        ),
        timeout=OP_TIMEOUT,
    )
    bugs.check(
        "22 search finds what the user said",
        r.status_code == 200
        and any("greet alpha" in one["content"] for one in r.json()["results"]),
        f"{r.status_code} {r.text[:400]}",
    )
    # === 22a memory search returns hits for worker conversation text
    async with bugs.step("22a memory search hit body for worker text"):
        rr = await asyncio.wait_for(
            host.http.get(
                f"/api/sessions/{graph_a}/search",
                params={"q": "greet", "k": 20, "mode": "fts"},
            ),
            timeout=OP_TIMEOUT,
        )
        if rr.status_code == 200:
            body = rr.json()
            hits = (
                body
                if isinstance(body, list)
                else (body.get("hits") or body.get("results") or [])
            )
            bugs.check(
                "memory search returns hits for worker turn text",
                bool(hits),
                f"empty hits; body={body}",
            )
            # CF-5: cluster-wide memory search must union hits from EVERY
            # cluster member, not just the primary's mirror. Alpha (w1)
            # and bravo (w2) live on distinct workers and each has its
            # own mirror ``.kohakutr`` host-side; opening only one of
            # them returned a one-sided result set. Both "greet alpha"
            # and "greet bravo" were typed (steps 4 + 13) so the FTS
            # hits must surface BOTH agents — verify via the ``agent``
            # discriminator on each result row.
            sources = {
                str((h.get("agent") if isinstance(h, dict) else "") or "") for h in hits
            }
            bugs.check(
                "CF-5: memory search unions hits from BOTH cluster members "
                "(alpha+bravo)",
                "alpha" in sources and "bravo" in sources,
                f"agents in hits={sources!r}; hits={hits!r}",
            )

    async with bugs.step("22a semantic search across worker conversations"):
        vector_query = "vectoronlyquerywithoutlexicalmatches"
        lexical = await asyncio.wait_for(
            host.http.get(
                f"/api/sessions/{graph_a}/search",
                params={"q": vector_query, "k": 20, "mode": "fts"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "22a lexical control succeeds", lexical.status_code == 200, lexical.text
        )
        if lexical.status_code == 200:
            bugs.check(
                "22a vector query has no FTS hits",
                lexical.json()["results"] == [],
                lexical.text,
            )
        semantic = await asyncio.wait_for(
            host.http.get(
                f"/api/sessions/{graph_a}/search",
                params={"q": vector_query, "k": 20, "mode": "semantic"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "22a semantic search succeeds", semantic.status_code == 200, semantic.text
        )
        if semantic.status_code == 200:
            hits = semantic.json()["results"]
            sources = {hit["agent"] for hit in hits}
            bugs.check(
                "22a semantic results include both workers",
                {"alpha", "bravo"}.issubset(sources),
                f"agents={sources!r}; hits={hits!r}",
            )

    # === 22a-bis. CF-5 viewer follow-up — cluster fan-out for /turns
    # and /events. The viewer endpoints share memory search's blind
    # spot: opening only the primary's mirror returns a one-sided view.
    # After CF-5 viewer fan-out, GET /turns and GET /events on the
    # cluster's primary sid must reach BOTH alpha (w1) and bravo (w2):
    # the turns of all together, the events of the creature asked for.
    async with bugs.step("22a-bis viewer /turns cluster fan-out"):
        rr = await asyncio.wait_for(
            host.http.get(
                f"/api/sessions/{graph_a}/turns",
                params={"aggregate": "true", "limit": 200},
            ),
            timeout=OP_TIMEOUT,
        )
        if rr.status_code == 200:
            body = rr.json()
            turns = body.get("turns") or []
            # In aggregate mode each row is a per-turn aggregate with NO
            # row-level ``agent`` field — the per-agent identities live
            # in the row's ``breakdown`` list (one entry per contributor
            # agent / sub-agent). Union those across every row to verify
            # both cluster members contributed.
            agents: set[str] = set()
            for t in turns:
                if not isinstance(t, dict):
                    continue
                for b in t.get("breakdown") or []:
                    if isinstance(b, dict):
                        a = b.get("agent")
                        if isinstance(a, str) and a:
                            agents.add(a)
            bugs.check(
                "CF-5-viewer: /turns unions rows from BOTH cluster "
                "members (alpha+bravo)",
                "alpha" in agents and "bravo" in agents,
                f"agents in turns breakdown={agents!r}; turns_count={len(turns)}",
            )
    async with bugs.step("22a-bis viewer /events of each creature of the team"):
        for name in ("alpha", "bravo"):
            rr = await asyncio.wait_for(
                host.http.get(
                    f"/api/sessions/{graph_a}/events",
                    params={"agent": name, "limit": 500},
                ),
                timeout=OP_TIMEOUT,
            )
            body = rr.json()
            bugs.check(
                f"CF-5-viewer: /events reads {name}, on whichever machine it is",
                rr.status_code == 200 and body["agent"] == name and body["events"],
                rr.text[:300],
            )

    # === 22b. service-protocol completeness — every per-creature
    # method must work against a WORKER creature, not just a local one.
    # These are the verbs missing from the earlier journey steps.
    async with bugs.step("22b native tool options on worker"):
        base = f"/api/sessions/{graph_a}/creatures/{a_id}"
        rr = await host.http.put(
            f"{base}/native-tool-options",
            json={"tool": "send_channel", "values": {"enabled": True}},
        )
        bugs.check(
            "22b an ordinary tool has no native options",
            rr.status_code == 400 and "send_channel" in rr.text,
            f"{rr.status_code} {rr.text[:300]}",
        )
    async with bugs.step("22c module options and toggle on worker"):
        budget = f"{base}/modules/plugin/budget"
        wanted = {"walltime_budget": {"hard": 654}}
        saved = await host.http.put(f"{budget}/options", json={"values": wanted})
        shown = await host.http.get(f"{budget}/options")
        bugs.check(
            "22c module options are saved and shown",
            shown.status_code == 200
            and shown.json()["options"]["walltime_budget"] == wanted["walltime_budget"],
            f"{saved.status_code} {saved.text[:200]} {shown.text[:300]}",
        )

        async def budget_enabled() -> bool:
            modules = (await host.http.get(f"{base}/modules")).json()["modules"]
            return next(m["enabled"] for m in modules if m["name"] == "budget")

        before = await budget_enabled()
        states = []
        for _ in range(2):
            await host.http.post(f"{budget}/toggle")
            states.append(await budget_enabled())
        bugs.check(
            "22c toggling a module twice switches it over and back",
            states == [not before, before],
            f"{before} -> {states}",
        )
    async with bugs.step("22d branch operations on worker"):
        # Get branches list.
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/branches"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "22d the first turn has one branch",
            rr.status_code == 200
            and [len(turn["branches"]) for turn in rr.json()][:1] == [1],
            f"{rr.status_code} {rr.text[:300]}",
        )
        # Edit a message + rerun.
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/{graph_a}/creatures/{a_id}/messages/0/edit",
                json={"content": "edited content"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "22d system message edit is rejected",
            rr.status_code == 409
            and rr.json().get("detail") == "message 0 cannot be edited",
            f"{rr.status_code} {rr.text}",
        )
        # Rewind to message 0.
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/{graph_a}/creatures/{a_id}/messages/0/rewind"
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "22d rewind on worker 200",
            rr.status_code == 200,
            f"{rr.status_code}",
        )

    async with bugs.step("22e jobs ops on worker"):
        # Get jobs list (we may not have a job, but the verb dispatches).
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/jobs"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "22e no jobs run on worker",
            rr.status_code == 200 and rr.json() == [],
            f"{rr.status_code} {rr.text[:300]}",
        )
        stop = await host.http.post(f"{base}/tasks/nonexistent/stop")
        promote = await host.http.post(f"{base}/promote/nonexistent")
        bugs.check(
            "22e a job that does not exist is said to be missing",
            stop.status_code == 404 and promote.json() == {"status": "not_found"},
            f"{stop.status_code} {stop.text} {promote.status_code} {promote.text}",
        )

    async with bugs.step("22f sinks list + delete on worker"):
        sinks = f"/api/sessions/wiring/{graph_a}/creatures/{a_id}/sinks"
        rr = await host.http.get(sinks)
        gone = await host.http.delete(f"{sinks}/nonexistent")
        bugs.check(
            "22f no sinks on worker",
            rr.json() == {"sinks": []} and gone.json() == {"status": "not_found"},
            f"{rr.text[:200]} {gone.text[:200]}",
        )

    # === 23. user opens overview side-panels — env/triggers/options/branches/jobs
    async with bugs.step("23 creature side-panels"):
        for tail, label in [
            ("env", "env"),
            ("triggers", "triggers"),
            ("native-tool-options", "native-tool-options"),
            ("branches", "branches"),
            ("jobs", "jobs"),
            ("modules", "modules"),
        ]:
            rr = await asyncio.wait_for(
                host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/{tail}"),
                timeout=OP_TIMEOUT,
            )
            bugs.check(
                f"23 GET /{label} on worker creature 200",
                rr.status_code == 200,
                f"{rr.status_code} {rr.text[:300]}",
            )

    # === 24. user clicks the regenerate icon on alpha's last reply ===
    async with bugs.step("24 regenerate last turn"):
        rr = await asyncio.wait_for(
            host.http.post(f"/api/sessions/{graph_a}/creatures/{a_id}/regenerate"),
            timeout=OP_TIMEOUT * 2,
        )
        bugs.check(
            "24 regenerate endpoint 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )

    # === 24a. branch sequence: drive a third turn on worker, edit a
    # previous turn's content, verify history reflects the edit.  This
    # exercises edit→branch on a worker-hosted creature, not just the
    # canned shape-check from step 22d.
    async with bugs.step("24a branch sequence (edit-then-history)"):
        # Drive one more user turn so the conversation has at least
        # three turns (greet alpha / alpha second turn / branch turn).
        try:
            async with host.api_ws(chat_url_a) as ws:
                t3, _ = await asyncio.wait_for(
                    _drain_chat(ws, "branch turn three"),
                    timeout=OP_TIMEOUT * 2,
                )
        except asyncio.TimeoutError:
            pass
        # Pre-edit history length.
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/history"),
            timeout=OP_TIMEOUT,
        )
        pre_len = 0
        if rr.status_code == 200:
            pbody = rr.json()
            pre_len = len(pbody.get("messages") or pbody.get("events") or [])
        # Edit message at idx 1 (typically the first user turn).
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/{graph_a}/creatures/{a_id}/messages/1/edit",
                json={"content": "edited first user turn"},
            ),
            timeout=OP_TIMEOUT * 2,
        )
        bugs.check(
            "edit-message at idx 1 on worker returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        # Post-edit history must contain the new text.
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/history"),
            timeout=OP_TIMEOUT,
        )
        if rr.status_code == 200:
            body = rr.json()
            messages = body.get("messages") or body.get("events") or []
            joined = " ".join(str(m.get("content", "")) for m in messages)
            bugs.check(
                "post-edit history contains edited content",
                "edited first user turn" in joined,
                f"history joined: {joined[:400]} (pre_len={pre_len})",
            )

    # === 25. user changes the working-dir on alpha (UI inline edit) ==
    async with bugs.step("25 PUT working-dir"):
        new_wd = str(tmp_path / "alpha-wd")
        Path(new_wd).mkdir(parents=True, exist_ok=True)
        rr = await asyncio.wait_for(
            host.http.put(
                f"/api/sessions/{graph_a}/creatures/{a_id}/working-dir",
                json={"path": new_wd},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "PUT working-dir on worker creature 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )
        # Read it back — UI shows the value after select-worker.
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/working-dir"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "GET working-dir on worker creature 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )
        if rr.status_code == 200:
            wd = rr.json().get("pwd") or rr.json().get("working_dir") or ""
            bugs.check(
                "working-dir round-trips the new value to worker",
                wd and Path(wd).resolve() == Path(new_wd).resolve(),
                f"got wd={wd!r}, expected {new_wd!r}",
            )

    # === 26. user removes the direct-output wire (creature → creature) ==
    async with bugs.step("26 list and delete output edges"):
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/wiring/{graph_b}/creatures/{b_id}/outputs"),
            timeout=OP_TIMEOUT,
        )
        if rr.status_code == 200:
            edges = rr.json()["outputs"]
            if isinstance(edges, list) and edges:
                eid = edges[0].get("edge_id") or edges[0].get("id")
                if eid:
                    dd = await asyncio.wait_for(
                        host.http.delete(
                            f"/api/sessions/wiring/{graph_b}/creatures/{b_id}/outputs/{eid}"
                        ),
                        timeout=OP_TIMEOUT,
                    )
                    bugs.check(
                        "26 delete direct-output wire 200",
                        dd.status_code == 200,
                        f"{dd.status_code} {dd.text[:400]}",
                    )

    # === 26a. cross-node output wire: re-create alpha→bravo on the
    # cluster, list, delete by edge_id, verify it's gone.  Step 26
    # exercised the same-node edge on graph_b; this one drives the
    # cross-node create + list + delete loop end-to-end.
    async with bugs.step("26a cross-node output wire CRUD"):
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/wiring/{graph_a}/creatures/{a_id}/outputs",
                json={
                    "to": b_id,
                    "with_content": True,
                    "prompt_format": "simple",
                    "allow_self_trigger": False,
                },
            ),
            timeout=OP_TIMEOUT * 2,
        )
        bugs.check(
            "cross-node output wire alpha→bravo create 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )

    # === 26a.Drives. Each creature of the graph gets a Drive through the one
    # session, whichever machine it is on, and it can be opened and paused there.
    async with bugs.step("26a drives of a graph on two machines"):
        at = f"/api/sessions/{graph_a}/drives"
        for creature in (a_id, b_id):
            body = {
                "kind": "goal",
                "title": f"for {creature}",
                "assignee_creature_id": creature,
                "spec": {"objective": "Count the jars", "autonomy": "manual"},
            }
            rr = await asyncio.wait_for(host.http.post(at, json=body), OP_TIMEOUT)
            bugs.check(f"a drive for {creature}", rr.status_code == 200, rr.text[:400])
            if rr.status_code != 200:
                continue
            made = rr.json()
            asked = {"target_status": "paused", "expected_revision": made["revision"]}
            rr = await asyncio.wait_for(
                host.http.post(f"{at}/{made['drive_id']}/transition", json=asked),
                OP_TIMEOUT,
            )
            bugs.check(f"{creature}'s is paused", rr.status_code == 200, rr.text[:400])
            rr = await asyncio.wait_for(host.http.get(at), OP_TIMEOUT)
            kept = {row["drive_id"]: row["status"] for row in rr.json()["drives"]}
            bugs.check(
                f"{creature}'s is listed as paused",
                kept.get(made["drive_id"]) == "paused",
                str(kept),
            )

    # === 26a.B7. With alpha→bravo cross-node output wire active,
    # drive an alpha turn — the wire fires on finalisation.  Bravo is not in
    # w1's own engine: the emission goes over the host, without a warning
    # that the target is unresolved.
    async with bugs.step("26b B7 cross-node output wire emit + no misleading WARN"):
        # Snapshot pre-emit WARN count so we attribute new records to
        # this step only.
        if wiring_handler is None:
            pre_warns = 0
        else:
            pre_warns = sum(
                1
                for r in wiring_handler.records
                if r.levelno >= logging.WARNING
                and "target unresolved" in str(r.getMessage())
            )
        emit_text = ""
        try:
            async with host.api_ws(chat_url_a) as ws:
                emit_text, _frames = await asyncio.wait_for(
                    _drain_chat(ws, "alpha emit toward bravo via wire"),
                    timeout=OP_TIMEOUT * 2,
                )
        except asyncio.TimeoutError:
            bugs.record("B7 alpha emit-turn hung", "WS TimeoutError")
        # Settle for cross-node relay + bravo's triggered turn to drain.
        await asyncio.sleep(1.0)
        # --- Half 1: delivery actually succeeded -----------------
        # The wire forwards alpha's reply text to bravo's
        # conversation. We observe bravo's recorded history via the
        # public HTTP API (not internal state) and require some
        # non-empty alpha reply text to surface.
        bugs.check(
            "B7 half-1: alpha actually produced reply text to forward",
            bool(emit_text) and "ERROR:" not in emit_text,
            f"emit_text={emit_text!r}",
        )
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_b}/creatures/{b_id}/history"),
            timeout=OP_TIMEOUT,
        )
        if rr.status_code == 200:
            hbody = rr.json()
            messages = hbody.get("messages") or hbody.get("events") or []
            joined = " ".join(
                str(m.get("content", "")) for m in messages if isinstance(m, dict)
            )
            bugs.check(
                "B7 half-1: cross-node output wire delivered alpha's reply to bravo",
                bool(emit_text) and emit_text.strip() and emit_text.strip() in joined,
                f"emit_text={emit_text!r}; bravo history joined={joined[:600]!r}",
            )
        # --- Half 2: misleading WARN must NOT have fired ---------
        if wiring_handler is not None:
            new_unresolved = [
                r
                for r in wiring_handler.records
                if r.levelno >= logging.WARNING
                and "target unresolved" in str(r.getMessage())
            ][pre_warns:]
            # Sanity: at minimum the handler captured SOMETHING from
            # the wiring logger during the run; if it captured zero
            # records the test is mis-instrumented, not the
            # framework.
            bugs.check(
                "B7: wiring-logger handler captured at least one record",
                bool(wiring_handler.records),
                "no records captured — handler attached to wrong logger",
            )
            bugs.check(
                "B7 half-2: no misleading 'target unresolved' WARN on cross-node emit",
                not new_unresolved,
                f"captured WARNs: "
                f"{[(r.getMessage(), getattr(r, 'target', None)) for r in new_unresolved]}",
            )
        # List edges, pick the alpha→bravo one, DELETE it.
        ll = await asyncio.wait_for(
            host.http.get(f"/api/sessions/wiring/{graph_a}/creatures/{a_id}/outputs"),
            timeout=OP_TIMEOUT,
        )
        if ll.status_code == 200:
            edges_body = ll.json()
            # Endpoint returns either {"edges":[…]} or {"outputs":[…]}
            # or a bare list depending on shape.  Accept all three.
            if isinstance(edges_body, dict):
                edges = edges_body.get("edges") or edges_body.get("outputs") or []
            else:
                edges = edges_body or []
            cand = None
            if isinstance(edges, list):
                for e in edges:
                    if not isinstance(e, dict):
                        continue
                    dst = e.get("to_creature_id") or e.get("to")
                    if dst == b_id:
                        cand = e
                        break
            bugs.check(
                "cross-node alpha→bravo edge listable in /outputs",
                cand is not None,
                f"edges body: {edges_body}",
            )
            if cand is not None:
                eid = cand.get("edge_id") or cand.get("id")
                if eid:
                    dd = await asyncio.wait_for(
                        host.http.delete(
                            f"/api/sessions/wiring/{graph_a}/creatures/{a_id}/outputs/{eid}"
                        ),
                        timeout=OP_TIMEOUT,
                    )
                    bugs.check(
                        "cross-node output wire DELETE 200",
                        dd.status_code == 200,
                        f"{dd.status_code} {dd.text[:300]}",
                    )
                    # Verify gone.
                    rr2 = await asyncio.wait_for(
                        host.http.get(
                            f"/api/sessions/wiring/{graph_a}/creatures/{a_id}/outputs"
                        ),
                        timeout=OP_TIMEOUT,
                    )
                    if rr2.status_code == 200:
                        b2 = rr2.json()
                        e2 = b2["outputs"]
                        still = any(
                            (e.get("edge_id") or e.get("id")) == eid
                            for e in e2
                            if isinstance(e, dict)
                        )
                        bugs.check(
                            "cross-node output wire absent after DELETE",
                            not still,
                            f"still present in {e2}",
                        )

    # === 27. user removes a wire (creature → channel) via the wire DELETE ==
    async with bugs.step("27 delete creature → channel wire"):
        # alpha hears bravo on ch2: that holds the two together without this wire.
        hears = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{graph_a}/creatures/{a_id}/wire",
                json={"channel": "ch2", "direction": "listen"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check("27 alpha hears ch2", hears.status_code == 200, hears.text[:300])
        dd = await asyncio.wait_for(
            host.http.request(
                "DELETE",
                f"/api/sessions/topology/{graph_a}/creatures/{a_id}/wire",
                json={"channel": "ch1", "direction": "send"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "27 delete alpha → ch1 wire 200",
            dd.status_code == 200,
            f"{dd.status_code} {dd.text[:400]}",
        )
        teams = await _teams(host)
        bugs.check(
            "27 the two stay together by ch2",
            any({a_id, b_id} <= team for team in teams),
            repr(teams),
        )

    # === 27b. A privileged creature sends without a send wire =====
    # Step 27 deleted alpha's SEND wire on ch1.  The user added alpha, so it
    # is privileged and its ``send_message`` still goes out on ch1.
    async with bugs.step("27b' send_message of a privileged creature without a wire"):
        try:
            async with host.api_ws(
                f"/ws/sessions/{graph_a}/creatures/{a_id}/chat"
            ) as ws_a:
                text_a, frames_a = await asyncio.wait_for(
                    _drain_chat(ws_a, "alpha legacy send unwired"),
                    timeout=OP_TIMEOUT * 3,
                )
        except asyncio.TimeoutError:
            bugs.record(
                "27b' alpha chat hung while emitting legacy send_message",
                "w1 inproc",
            )
            text_a, frames_a = "", []
        await asyncio.sleep(0.5)
        rh_a = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_a}/creatures/{a_id}/history"),
            timeout=OP_TIMEOUT,
        )
        history_joined_a = ""
        if rh_a.status_code == 200:
            hbody_a = rh_a.json()
            msgs_a = hbody_a.get("messages") or hbody_a.get("events") or []
            history_joined_a = json.dumps(msgs_a)
        frames_joined_a = json.dumps(frames_a)
        refused_a = (
            "not wired as sender" in history_joined_a.lower()
            or "not wired as sender" in frames_joined_a.lower()
            or "not wired as sender" in text_a.lower()
        )
        tool_emitted_a = any(
            str(f.get("type", "")).startswith("tool") for f in frames_a
        )
        bugs.check(
            "27b' precondition: alpha emitted a send_message tool call",
            tool_emitted_a,
            f"frames: {[f.get('type') for f in frames_a]}; text={text_a!r}",
        )
        bugs.check(
            "27b': alpha send_message(ch1) is not refused",
            not refused_a,
            f"history={history_joined_a[:600]!r}; "
            f"text={text_a!r}; "
            f"frame_types={[f.get('type') for f in frames_a]}",
        )
        rch_a = await asyncio.wait_for(
            host.http.get(f"/api/sessions/topology/{graph_a}/channels/ch1"),
            timeout=OP_TIMEOUT,
        )
        ch_history_a: list = []
        if rch_a.status_code == 200:
            body_a = rch_a.json()
            ch_history_a = body_a.get("history") or body_a.get("messages") or []
        arrived_a = any(
            "alpha speaks unwired" in str(m.get("content", ""))
            for m in ch_history_a
            if isinstance(m, dict)
        )
        bugs.check(
            "27b': alpha send_message without a wire reached ch1",
            arrived_a,
            f"ch1 history: {ch_history_a!r}",
        )

    # === 28. user deletes the channel itself =====================
    async with bugs.step("28 delete channel"):
        dd = await asyncio.wait_for(
            host.http.request(
                "DELETE",
                f"/api/sessions/topology/{graph_a}/channels/ch2",
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "28 delete channel ch2 200",
            dd.status_code == 200 and dd.json().get("removed") == "ch2",
            f"{dd.status_code} {dd.text[:300]}",
        )
        # It is gone for the creatures of both workers.
        graphs = (await host.http.get("/api/runtime/graph")).json()["graphs"]
        users = [
            c["name"]
            for graph in graphs
            for c in graph["creatures"]
            if "ch2" in [*c["send_channels"], *c["listen_channels"]]
        ]
        bugs.check("28 nobody is on ch2 any more", users == [], str(users))

    # === 29. user spawns a terrarium-from-recipe (not just a creature) ==
    async with bugs.step("29 list terrarium configs + spawn one"):
        rr = await asyncio.wait_for(
            host.http.get("/api/configs/terrariums"), timeout=OP_TIMEOUT
        )
        bugs.check(
            "29 terrarium config list 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )

    # === 29b. /connect via unified topology endpoint =============
    async with bugs.step("29b unified /connect alpha → bravo via ch1"):
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{graph_a}/connect",
                json={"sender": a_id, "receiver": b_id, "channel": "ch1"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "29b unified /connect returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )
        # B1 (post-/connect re-check) — the cluster-fold invariant must
        # hold after the unified /connect endpoint as well, not just
        # after the wire-listen path exercised in step 10a.
        await asyncio.sleep(0.5)
        ls = await asyncio.wait_for(
            host.http.get("/api/sessions/active"), timeout=OP_TIMEOUT
        )
        if ls.status_code == 200:
            ll = ls.json()
            if isinstance(ll, dict):
                ll = ll.get("sessions") or []
            cluster_entries = 0
            for entry in ll or []:
                sid = entry.get("session_id") if isinstance(entry, dict) else None
                if not sid:
                    continue
                rf = await asyncio.wait_for(
                    host.http.get(f"/api/sessions/active/{sid}"),
                    timeout=OP_TIMEOUT,
                )
                if rf.status_code != 200:
                    continue
                cr = rf.json().get("creatures", []) or []
                cids = {
                    c.get("creature_id") or c.get("agent_id")
                    for c in cr
                    if isinstance(c, dict)
                }
                if {a_id, b_id} <= cids:
                    cluster_entries += 1
            bugs.check(
                "B1 post-/connect: exactly ONE folded session listing",
                cluster_entries == 1,
                f"cluster_entries={cluster_entries}; listings={ll!r}",
            )

    # === 29b'. The listener after /connect sends too ==============
    # /connect wired alpha=SEND and bravo=LISTEN on ch1.  bravo has no send
    # wire but is privileged, so its ``send_channel`` reaches ch1 on alpha's
    # machine.
    async with bugs.step("29b' send_channel of a privileged creature without a wire"):
        try:
            async with host.api_ws(
                f"/ws/sessions/{graph_b}/creatures/{b_id}/chat"
            ) as ws_b:
                text_b, frames_b = await asyncio.wait_for(
                    _drain_chat(ws_b, "bravo send unwired"),
                    timeout=OP_TIMEOUT * 3,
                )
        except asyncio.TimeoutError:
            bugs.record(
                "29b' bravo chat hung while emitting send_channel",
                "w2 inproc",
            )
            text_b, frames_b = "", []
        await asyncio.sleep(0.5)
        rh = await asyncio.wait_for(
            host.http.get(f"/api/sessions/{graph_b}/creatures/{b_id}/history"),
            timeout=OP_TIMEOUT,
        )
        history_joined = ""
        if rh.status_code == 200:
            hbody = rh.json()
            msgs = hbody.get("messages") or hbody.get("events") or []
            history_joined = json.dumps(msgs)
        # Frames may also carry the tool result; merge for the assert.
        frames_joined = json.dumps(frames_b)
        refused = (
            "not wired as sender" in history_joined
            or "not wired as sender" in frames_joined
            or "not wired as sender" in text_b
        )
        # Sanity: bravo's LLM must have actually emitted the tool call.
        tool_emitted = any(str(f.get("type", "")).startswith("tool") for f in frames_b)
        bugs.check(
            "29b' precondition: bravo emitted a send_channel tool call",
            tool_emitted,
            f"frames: {[f.get('type') for f in frames_b]}; text={text_b!r}",
        )
        bugs.check(
            "29b': bravo send_channel(ch1) is not refused",
            not refused,
            f"history={history_joined[:600]!r}; "
            f"text={text_b!r}; "
            f"frame_types={[f.get('type') for f in frames_b]}",
        )
        rch = await asyncio.wait_for(
            host.http.get(f"/api/sessions/topology/{graph_a}/channels/ch1"),
            timeout=OP_TIMEOUT,
        )
        ch_history: list = []
        if rch.status_code == 200:
            body = rch.json()
            ch_history = body.get("history") or body.get("messages") or []
        arrived = any(
            "bravo speaks unwired" in str(m.get("content", ""))
            for m in ch_history
            if isinstance(m, dict)
        )
        bugs.check(
            "29b': bravo send_channel without a wire reached ch1 on w1",
            arrived,
            f"ch1 history: {ch_history!r}",
        )

    # === 29c. cross-creature flow via LLM-emitted tool call ======
    # The heart of multi-node: alpha's LLM emits a ``send_channel``
    # tool call; the engine dispatches it; the message broadcasts
    # on ch1; bravo (listening) gets a channel event and fires a
    # triggered turn whose reply we observe.  We reload alpha's
    # scripted LLM (via model switch — the subprocess seam re-reads
    # the script file on every new provider) so the *next* turn
    # starts at script[0] = a tool call.
    async with bugs.step("29c LLM-driven send_channel from alpha → bravo"):
        # Re-wire alpha → ch1 (step 27 may have removed it).
        rrw = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{graph_a}/creatures/{a_id}/wire",
                json={"channel": "ch1", "direction": "send"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "29c re-wire alpha → ch1 200",
            rrw.status_code == 200,
            f"{rrw.status_code} {rrw.text[:300]}",
        )
        # Build the bracket-format tool-call response.
        tool_call_text = (
            "[/send_channel]\n"
            "@@channel=ch1\n"
            "@@message=cross-node greeting from alpha\n"
            "[send_channel/]"
        )
        # In-process workers share the test process's scripted-LLM
        # holder (see ``install_scripted_llm`` setup at top).  The
        # match-gated entries pre-installed there fire when alpha
        # receives "please ping bravo" → emits send_channel; bravo
        # receives the broadcast "cross-node greeting" → replies.
        # No mid-test script rewrite needed.
        _ = tool_call_text  # keep the var alive for symmetry with subprocess journey
        # Drive alpha — its scripted LLM yields the tool call, the
        # parser dispatches send_channel, the engine broadcasts.
        try:
            async with host.api_ws(chat_url_a) as ws:
                text, frames = await asyncio.wait_for(
                    _drain_chat(ws, "please ping bravo"),
                    timeout=OP_TIMEOUT * 3,
                )
        except asyncio.TimeoutError:
            bugs.record(
                "29c alpha chat hung while emitting send_channel",
                f"w1 stderr: <inproc>",
            )
            text, frames = "", []
        # Behavior assert: alpha actually invoked the tool — we expect
        # to see at least one tool_start/tool_done frame on the WS.
        bugs.check(
            "29c alpha emitted a tool call (tool_* frames present)",
            any(f.get("type", "").startswith("tool") for f in frames),
            f"frames seen: {[f.get('type') for f in frames]}",
        )
        # Behavior assert: bravo's channel history shows the broadcast
        # alpha just sent.
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/topology/{graph_a}/channels/ch1"),
            timeout=OP_TIMEOUT,
        )
        if rr.status_code == 200:
            body = rr.json()
            history = body.get("history") or body.get("messages") or []
            bugs.check(
                "channel ch1 records alpha's broadcast",
                any(
                    "cross-node greeting" in str(m.get("content", "")) for m in history
                ),
                f"channel history: {history}",
            )

    # === 29b2. recipe-driven terrarium spawn on the host ============
    # Exercises ``terrarium/recipe/loader.py``, ``terrarium/root.py``,
    # ``terrarium/factory.py`` and the recipe → topology pipeline
    # that the dashboard's "New Terrarium" modal uses.
    async with bugs.step("29b2 recipe-driven terrarium spawn"):
        import yaml

        terra_dir = tmp_path / "terra_recipe"
        terra_dir.mkdir(parents=True, exist_ok=True)
        recipe_intake = _write_creature_config(terra_dir, "intake", "You are intake.")
        recipe_worker = _write_creature_config(terra_dir, "worker", "You are worker.")
        # The deployed bundle contains both named creature configurations.
        recipe = {
            "terrarium": {
                "name": "trio",
                "creatures": [
                    {
                        "name": "intake",
                        "config": recipe_intake.relative_to(terra_dir).as_posix(),
                        "channels": {"can_send": ["ops"]},
                    },
                    {
                        "name": "worker",
                        "config": recipe_worker.relative_to(terra_dir).as_posix(),
                        "channels": {"listen": ["ops"]},
                    },
                ],
                "channels": {
                    "ops": {
                        "description": "operations channel",
                    },
                },
            },
        }
        recipe_path = terra_dir / "terrarium.yaml"
        recipe_path.write_text(yaml.safe_dump(recipe), encoding="utf-8")
        default_url = "/api/settings/module-defaults/plugin/budget"
        saved = await host.http.put(
            default_url, json={"values": {"walltime_budget": {"hard": 321}}}
        )
        assert saved.status_code == 200, saved.text

        rr = await asyncio.wait_for(
            host.http.post(
                "/api/sessions/active/terrarium",
                json={"config_path": str(recipe_path), "on_node": "w1"},
            ),
            timeout=OP_TIMEOUT * 4,
        )
        bugs.check(
            "29b2 recipe terrarium spawn returns 200 (NOT 500)",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:600]}",
        )
        if rr.status_code == 200:
            deployed = rr.json()["creatures"]
            for member in deployed:
                module_url = f"/api/sessions/{rr.json()['session_id']}/creatures/{member['creature_id']}/modules/plugin/budget/options"
                current = await host.http.get(module_url)
                assert current.status_code == 200, current.text
                assert current.json()["options"]["walltime_budget"] == {"hard": 321}

            bugs.check(
                "29b2 recipe members are deployed together on w1",
                {member["name"] for member in deployed} == {"intake", "worker"}
                and all(member["home_node"] == "w1" for member in deployed),
                str(deployed),
            )
            topology = await asyncio.wait_for(
                host.http.get("/api/runtime/graph"), timeout=OP_TIMEOUT
            )
            bugs.check(
                "29b2 deployed recipe topology is readable",
                topology.status_code == 200,
                topology.text[:400],
            )
            if topology.status_code == 200:
                deployed_ids = {member["creature_id"] for member in deployed}
                members = {
                    member["name"]: member
                    for graph in topology.json()["graphs"]
                    for member in graph["creatures"]
                    if member["creature_id"] in deployed_ids
                }
                bugs.check(
                    "29b2 recipe connects intake to worker through ops",
                    members.get("intake", {}).get("send_channels") == ["ops"]
                    and "ops" in members.get("worker", {}).get("listen_channels", [])
                    and members["intake"]["graph_id"] == members["worker"]["graph_id"],
                    str(members),
                )
        # Legacy alias path — both should work for the same recipe.
        rr2 = await asyncio.wait_for(
            host.http.post(
                "/api/sessions/active/terrariums",
                json={"config_path": str(recipe_path), "on_node": "w1"},
            ),
            timeout=OP_TIMEOUT * 4,
        )
        bugs.check(
            "29b2 legacy /terrariums alias returns 200",
            rr2.status_code == 200,
            f"{rr2.status_code} {rr2.text[:300]}",
        )

    # === 29b3. the same recipe on two workers ======================
    # Both teams run and answer side by side; one is stopped and resumed
    # while the other works on.
    async with bugs.step("29b3 same recipe on two workers"):

        async def start_team(node: str) -> dict:
            rr = await asyncio.wait_for(
                host.http.post(
                    "/api/sessions/active/terrarium",
                    json={"config_path": str(recipe_path), "on_node": node},
                ),
                timeout=OP_TIMEOUT * 4,
            )
            assert rr.status_code == 200, f"{node}: {rr.status_code} {rr.text[:600]}"
            return rr.json()

        def ids_of(session: dict) -> dict[str, str]:
            return {c["name"]: c["creature_id"] for c in session["creatures"]}

        async def say(session: dict, message: str) -> tuple[str, set]:
            """The reply of the team's intake, and who sent it."""
            url = (
                f"/ws/sessions/{session['session_id']}"
                f"/creatures/{ids_of(session)['intake']}/chat"
            )
            async with host.api_ws(url) as ws:
                text, frames = await _drain_chat(ws, message)
            return text, {f.get("source") for f in frames if f.get("type") == "text"}

        def heard(worker, session: dict) -> list[str]:
            """What the user said to the team's intake, from its worker's file."""
            store = worker.engine._session_stores[session["session_id"]]
            return [
                e["content"]
                for e in store.get_events("intake")
                if e.get("type") == "user_input"
            ]

        one, two = await asyncio.gather(start_team("w1"), start_team("w2"))
        ids = [*ids_of(one).values(), *ids_of(two).values()]
        bugs.check("29b3 every creature has its own id", len(set(ids)) == 4, str(ids))
        replies = await asyncio.gather(
            say(one, "to team one: hello"), say(two, "to team two: hello")
        )
        bugs.check(
            "29b3 both teams answer at the same time",
            replies
            == [
                ("team one here", {"intake"}),
                ("team two here", {"intake"}),
            ],
            str(replies),
        )
        said = [heard(w1, one), heard(w2, two)]
        bugs.check(
            "29b3 each worker has only its own team's message",
            said == [["to team one: hello"], ["to team two: hello"]],
            str(said),
        )

        stopped = await asyncio.wait_for(
            host.http.delete(f"/api/sessions/active/{two['session_id']}"),
            timeout=OP_TIMEOUT,
        )
        assert stopped.status_code == 200, stopped.text
        reply = await say(one, "to team one: still there?")
        bugs.check(
            "29b3 the other team works on after the stop",
            reply == ("team one here", {"intake"}),
            str(reply),
        )
        resumed = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/{two['session_id']}/resume", json={"on_node": "w2"}
            ),
            timeout=OP_TIMEOUT * 4,
        )
        assert resumed.status_code == 200, resumed.text
        two = resumed.json()["session"]
        ids = [*ids_of(one).values(), *ids_of(two).values()]
        bugs.check("29b3 ids stay apart after resume", len(set(ids)) == 4, str(ids))
        replies = await asyncio.gather(
            say(one, "to team one: again"), say(two, "to team two: again")
        )
        bugs.check(
            "29b3 both teams answer after the resume",
            replies
            == [
                ("team one here", {"intake"}),
                ("team two here", {"intake"}),
            ],
            str(replies),
        )
        said = heard(w2, two)
        bugs.check(
            "29b3 the resumed team goes on in its own conversation",
            said == ["to team two: hello", "to team two: again"],
            str(said),
        )
        for team in (one, two):
            closed = await host.http.delete(
                f"/api/sessions/active/{team['session_id']}"
            )
            assert closed.status_code == 200, closed.text

    # === 29c2. LLM-driven privileged tool: spawn charlie ============
    # Alpha (privileged) emits a ``group_add_node`` tool call when
    # the user types "please spawn charlie".  Exercises
    # tools_group_lifecycle + topology mutation + creature_host.
    async with bugs.step("29c2 group_add_node via LLM tool call"):
        try:
            async with host.api_ws(chat_url_a) as ws:
                text, frames = await asyncio.wait_for(
                    _drain_chat(ws, "please spawn charlie"),
                    timeout=OP_TIMEOUT * 3,
                )
        except asyncio.TimeoutError:
            bugs.record(
                "29c2 alpha chat hung while emitting group_add_node",
                f"frames seen: {[f.get('type') for f in (frames or [])]}",
            )
            text, frames = "", []
        # After the privileged tool, alpha's graph should have a new
        # member named "charlie".  Behavior assert via snapshot.
        snap = await asyncio.wait_for(
            host.http.get("/api/runtime/graph"), timeout=OP_TIMEOUT
        )
        if snap.status_code == 200:
            graphs = snap.json().get("graphs", []) or []
            all_names: list[str] = []
            for g in graphs:
                for c in g.get("creatures", []) or []:
                    all_names.append(c.get("name", ""))
            bugs.check(
                "29c2 charlie creature appears in runtime graph after spawn",
                "charlie" in all_names,
                f"creature names after spawn: {all_names}",
            )

    # === 29c3. More LLM-driven privileged tool calls ============
    # Exercise group_status, group_channel (add), group_wire (add) via
    # the LLM to hit tools_group_status.py / tools_group_channel.py /
    # tools_group_wire.py more thoroughly.
    async with bugs.step("29c3 group_status / group_channel / group_wire via LLM"):
        for prompt in [
            "show graph status",
            "write to bravo directly",
            "add a new channel called privops",
            "wire alpha to charlie directly",
        ]:
            try:
                async with host.api_ws(chat_url_a) as ws:
                    text, frames = await asyncio.wait_for(
                        _drain_chat(ws, prompt),
                        timeout=OP_TIMEOUT * 3,
                    )
            except asyncio.TimeoutError:
                bugs.record(
                    f"29c3 alpha hung on prompt={prompt!r}",
                    f"frames seen: {[f.get('type') for f in (frames or [])]}",
                )

    # The group tools of alpha on w1 see bravo on w2 and write to it.
    async with bugs.step("29c3a group_status and group_send cover both workers"):
        store = w1.engine._session_stores.get(w1.engine.get_creature(a_id).graph_id)
        reports = [
            str(event.get("output") or event.get("result") or "")
            for _agent, event in store.get_all_events()
            if isinstance(event, dict)
            and event.get("type") == "tool_result"
            and event.get("name") == "group_status"
        ]
        bugs.check(
            "group_status on w1 lists bravo with its machine",
            any(b_id in one and ", on w2" in one for one in reports),
            repr(reports)[:600],
        )
        read = ""
        for _ in range(300):
            read = str(
                w2.engine.get_creature(b_id).agent.controller.conversation.to_messages()
            )
            if "[direct from" in read:
                break
            await asyncio.sleep(0.1)
        bugs.check(
            "group_send from w1 reaches bravo once",
            read.count("] direct word to bravo") == 1,
            read[-600:],
        )

    # === 29c3b. The host applies the rules to a peer worker's creature ===
    async with bugs.step(
        "29c3b group_remove_node keeps a privileged peer-worker creature"
    ):
        cross_err_seen = False
        observed: list[dict] = []

        def _worker_cross_cluster_result() -> tuple[bool, list[dict]]:
            """Read the target rejection from alpha's persisted tool result."""
            try:
                creature = w1.engine.get_creature(a_id)
                store = w1.engine._session_stores.get(creature.graph_id)
            except Exception:
                return False, []
            if store is None:
                return False, []
            rows: list[dict] = []
            seen = False
            for _agent, ev in store.get_all_events():
                if not isinstance(ev, dict) or ev.get("type") != "tool_result":
                    continue
                if "group_remove_node" not in str(ev.get("name") or ""):
                    continue
                err_text = str(ev.get("error") or "")
                rows.append({"name": ev.get("name"), "error": err_text[:200]})
                if "is privileged; only the user can remove it" in err_text:
                    seen = True
            return seen, rows

        try:
            # The ScriptedLLM match-gated ``please remove bravo`` entry can race
            # a prior async turn on some platforms, so the first send may not
            # emit ``group_remove_node``.  Retry the chat up to three times,
            # rearming alpha's match-gated entry between attempts (test-only
            # surgery; production never reaches into ScriptedLLM internals).
            for attempt in range(3):
                if attempt > 0:
                    try:
                        alpha_llm = getattr(
                            w1.engine.get_creature(a_id).agent, "llm", None
                        )
                        if alpha_llm is not None and hasattr(
                            alpha_llm, "_used_indices"
                        ):
                            alpha_llm._used_indices.clear()
                    except Exception:
                        pass
                async with host.api_ws(chat_url_a) as ws:
                    await asyncio.wait_for(
                        _drain_chat(ws, "please remove bravo"),
                        timeout=OP_TIMEOUT * 3,
                    )
                # Tool execution -> event write into the worker store is a short
                # async hop after the chat WS closes; settle briefly, then read
                # the authoritative worker store.
                await asyncio.sleep(0.5)
                cross_err_seen, observed = _worker_cross_cluster_result()
                if cross_err_seen:
                    break
        except asyncio.TimeoutError:
            bugs.record(
                "29c3b alpha chat hung while emitting cross-cluster group_remove_node",
                "",
            )
        bugs.check(
            "group_remove_node keeps a privileged creature of another worker",
            cross_err_seen,
            "expected the rule for privileged creatures; "
            f"group_remove_node tool_results={observed!r}",
        )
        bugs.check(
            "rejected group_remove_node leaves bravo running",
            w2.engine.get_creature(b_id).is_running,
            b_id,
        )

    # === 29c3c. A creature starts another one on the other worker ===
    async with bugs.step("29c3c group_add_node on w2, removed by the user"):
        lead = w1.engine.get_creature(a_id)

        async def spawn(**args):
            # Of the looks that are free the first is given, not any of them.
            with patch.object(choice, "random", SimpleNamespace(choice=min)):
                return await asyncio.wait_for(
                    lead.agent.registry.get_tool("group_add_node").execute(
                        {"config_path": str(cfg_alpha), **args},
                        context=lead.agent.executor._build_tool_context(),
                    ),
                    timeout=OP_TIMEOUT * 3,
                )

        # alpha looks as w2 would have delta look if it knew only its own creatures.
        on_w2 = [c.look for c in w2.engine.list_creatures()]
        with patch.object(choice, "random", SimpleNamespace(choice=min)):
            first = choice.pick((), (), on_w2)
        await host.http.post(
            f"/api/sessions/active/{graph_a}/creatures/{a_id}/look",
            json={"look": first},
        )
        made = await spawn(name="delta", machine="w2", task="look around on w2")
        bugs.check("group_add_node starts delta on w2", not made.error, made.error)
        if not made.error:
            delta_id = json.loads(made.output)["creature_id"]
            delta = w2.engine.get_creature(delta_id)
            snap = await host.http.get("/api/runtime/graph")
            teams = [
                {c["creature_id"]: c for c in graph["creatures"]}
                for graph in snap.json()["graphs"]
            ]
            drawn = next((team for team in teams if delta_id in team), {})
            bugs.check(
                "delta is drawn below alpha in one graph",
                a_id in drawn and drawn[delta_id]["parent_creature_id"] == a_id,
                repr(teams)[:600],
            )
            beside = json.loads((await spawn(name="echo")).output)["creature_id"]
            worn = [
                w1.engine.get_creature(a_id).look,
                delta.look,
                w1.engine.get_creature(beside).look,
            ]
            bugs.check(
                "nobody in a team of two machines looks like another",
                len(set(worn)) == 3 and all(worn),
                repr(worn),
            )
            await host.http.delete(
                f"/api/sessions/active/{lead.graph_id}/creatures/{beside}"
            )
            for _ in range(300):
                read = str(delta.agent.controller.conversation.to_messages())
                if "look around on w2" in read:
                    break
                await asyncio.sleep(0.1)
            bugs.check(
                "delta got its first task", "look around on w2" in read, read[-600:]
            )
            gone = await asyncio.wait_for(
                host.http.delete(
                    f"/api/sessions/active/{lead.graph_id}/creatures/{delta_id}"
                ),
                timeout=OP_TIMEOUT * 2,
            )
            bugs.check(
                "the user removes delta from the session of alpha",
                gone.status_code == 200 and delta_id not in w2.engine,
                f"{gone.status_code} {gone.text[:300]}",
            )

    # === 29c4. /command framework command (compact / status) ====
    # The /command endpoint runs framework commands like /compact,
    # /status that the chat input bar recognizes.  Exercises
    # api/routes/sessions_v2/creatures_command.py + commands/.
    async with bugs.step("29c4 framework /command compact"):
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/{graph_a}/creatures/{a_id}/command",
                json={"command": "compact"},
            ),
            timeout=OP_TIMEOUT * 2,
        )
        bugs.check(
            "29c4 /command compact succeeds",
            rr.status_code == 200 and rr.json()["success"] is True,
            f"{rr.status_code} {rr.text[:300]}",
        )

    # === 29c5. The user renames alpha and gives it another look; its machine
    # and the graph follow ===
    async with bugs.step("29c5 rename a creature on a worker"):
        by_id = f"/api/sessions/active/agents/{a_id}/rename"
        in_session = f"/api/sessions/active/{graph_a}/creatures/{a_id}/rename"
        for url, name in ((by_id, "alpha-two"), (in_session, "alpha")):
            rr = await host.http.post(url, json={"name": name})
            graphs = (await host.http.get("/api/runtime/graph")).json()["graphs"]
            shown = [
                c["name"]
                for graph in graphs
                for c in graph["creatures"]
                if c["creature_id"] == a_id
            ]
            by_name = await host.http.get(
                f"/api/sessions/{graph_a}/creatures/{name}/working-dir"
            )
            bugs.check(
                f"29c5 alpha is called {name!r} everywhere",
                rr.status_code == 200
                and rr.json()["name"] == name
                and w1.engine.get_creature(a_id).name == name
                and shown == [name]
                and by_name.status_code == 200,
                f"{rr.status_code} {rr.text[:300]} graph={shown} {by_name.text}",
            )

        in_session = f"/api/sessions/active/{graph_a}/creatures/{a_id}/look"
        refused = await host.http.post(in_session, json={"look": "nobody"})
        rr = await host.http.post(in_session, json={"look": "kohaku"})
        graphs = (await host.http.get("/api/runtime/graph")).json()["graphs"]
        shown = [
            c["look"]
            for graph in graphs
            for c in graph["creatures"]
            if c["creature_id"] == a_id
        ]
        bugs.check(
            "29c5 alpha has the look the user chose on its machine and here",
            refused.status_code == 400
            and rr.status_code == 200
            and w1.engine.get_creature(a_id).look == "kohaku"
            and shown == ["kohaku"],
            f"{refused.text[:300]} {rr.status_code} {rr.text[:300]} graph={shown}",
        )

    # === 29d. /disconnect via unified topology endpoint ==========
    async with bugs.step("29d unified /disconnect alpha → bravo"):
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{graph_a}/disconnect",
                json={"sender": a_id, "receiver": b_id, "channel": "ch1"},
            ),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "29d unified /disconnect returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )
        teams = await _teams(host)
        bugs.check(
            "29d without a line between them they are two sessions",
            not any({a_id, b_id} <= team for team in teams),
            repr(teams),
        )
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/topology/{graph_a}/connect",
                json={"sender": a_id, "receiver": b_id, "channel": "ch1"},
            ),
            timeout=OP_TIMEOUT,
        )
        teams = await _teams(host)
        bugs.check(
            "29d connected again they are one",
            rr.status_code == 200 and any({a_id, b_id} <= team for team in teams),
            f"{rr.status_code} {rr.text[:300]} {teams!r}",
        )

    # === 29e. session list shows our session with persisted state =
    async with bugs.step("29e dashboard session listing"):
        rr = await asyncio.wait_for(
            host.http.get(f"/api/sessions/active/{graph_a}"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "29e active session detail 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )
        # Multi-creature sessions belong to the terrarium compatibility view.
        rr = await asyncio.wait_for(
            host.http.get("/api/sessions/active/agents"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "29e dashboard /agents excludes the multi-creature session",
            rr.status_code == 200
            and not any(
                any(
                    member.get("creature_id") == a_id for member in c["graph_creatures"]
                )
                for c in (
                    rr.json()
                    if isinstance(rr.json(), list)
                    else rr.json().get("agents", [])
                )
                if isinstance(c, dict)
            ),
            f"{rr.status_code} body={rr.text[:400]}",
        )
        teams = await asyncio.wait_for(
            host.http.get("/api/sessions/active/terrariums"), timeout=OP_TIMEOUT
        )
        bugs.check(
            "29e dashboard /terrariums contains alpha's team",
            teams.status_code == 200
            and any(
                member["creature_id"] == a_id
                for team in teams.json()
                for member in team["creatures"].values()
            ),
            f"{teams.status_code} {teams.text[:400]}",
        )

    # === 29f. Drive over lab: node-targeted settings + routed Drive ======
    async with bugs.step("29f Drive node-settings + routed create/read"):
        svc = get_service()
        admin = ActorRef("service", "ops")
        # Node-targeted settings reach w1's studio.settings adapter over real WS.
        rr = await host.http.get("/api/settings/drives", params={"node": "w1"})
        status_body = rr.json()
        bugs.check(
            "29f node drive settings status 200 for w1",
            rr.status_code == 200 and status_body.get("node") == "w1",
            f"{rr.status_code} {rr.text[:200]}",
        )
        good = {
            "schema_version": 1,
            "runtime": {"enabled": True},
            "registrations": {"generic": {"enabled": True, "options": {}}},
        }
        # The save API demands an explicit optimistic precondition (design §8.4):
        # pass the current on-disk revision, exactly as every real UI adapter does.
        cur_rev = status_body.get("settings_revision")
        rr = await host.http.put(
            "/api/settings/drives",
            params={"node": "w1"},
            json={"settings": good, "expected_revision": cur_rev},
        )
        bugs.check(
            "29f node drive settings save 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:200]}",
        )
        good_rev = rr.json().get("revision") if rr.status_code == 200 else None
        # Create a Drive on alpha's (w1) graph through the MultiNode service; it
        # must route to the home worker and read back with home == w1.
        info = await svc.get_creature_info(a_id)
        gid = getattr(info, "graph_id", None)
        if bugs.check("29f resolved alpha graph id", bool(gid), str(info)):
            view = await svc.create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="watch-deploy",
                    scope_type="graph",
                    scope_id=gid,
                    owner=admin,
                    owner_scope="service",
                    created_by=admin,
                ),
                graph_id=gid,
                actor=admin,
                is_privileged=True,
            )
            did = view.record.drive_id
            got = await svc.get_drive(did, actor=admin, is_privileged=True)
            bugs.check(
                "29f drive routed create+read over WS",
                got is not None and got.record.drive_id == did,
                str(got),
            )
            bugs.check(
                "29f drive home resolves to w1",
                svc._drive_routes.get_drive_home(did) == "w1",
                str(svc._drive_routes.get_drive_home(did)),
            )
            listed = await svc.list_drives(actor=admin, is_privileged=True)
            bugs.check(
                "29f drive appears in cluster fan-out list",
                did in {v.record.drive_id for v in listed},
                "",
            )
        # Unavailable-registration path: enabling a registration the worker
        # cannot load makes apply reject, never silently substitute (design §8.6).
        bogus = {
            "schema_version": 1,
            "runtime": {"enabled": True},
            "registrations": {"no-such-reg": {"enabled": True, "options": {}}},
        }
        await host.http.put(
            "/api/settings/drives",
            params={"node": "w1"},
            json={"settings": bogus, "expected_revision": good_rev},
        )
        rr = await host.http.post("/api/settings/drives/apply", params={"node": "w1"})
        bugs.check(
            "29f unavailable-registration apply is typed non-live",
            rr.status_code == 200
            and rr.json().get("result") in {"rejected", "restart_required"},
            f"{rr.status_code} {rr.text[:200]}",
        )

    # === 30. user stops bravo; alpha keeps running ==============
    async with bugs.step("30 stop bravo, alpha continues"):
        rr = await asyncio.wait_for(
            host.http.post(f"/api/sessions/{graph_a}/creatures/{b_id}/stop"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "30 stop bravo 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:300]}",
        )
        frames = []
        try:
            async with host.api_ws(chat_url_a) as ws:
                text, frames = await asyncio.wait_for(
                    _drain_chat(ws, "alpha after bravo gone"),
                    timeout=OP_TIMEOUT * 2,
                )
        except asyncio.TimeoutError:
            bugs.record(
                "30 alpha chat after bravo stopped (TimeoutError)",
                f"w1 stderr: <inproc>",
            )
            text = ""
        bugs.check(
            "30 alpha still responds after bravo stopped",
            bool(text) and "ERROR:" not in text,
            f"reply={text!r}",
        )
        # Other sessions live on the same workers; none of them may answer here. Charlie
        # is of this team and may still answer the turn before.
        sources = {f.get("source") for f in frames if f.get("type") == "text"}
        bugs.check(
            "30 only alpha's team answers alpha's message",
            {"alpha"} <= sources <= {"alpha", "charlie"},
            f"sources={sources!r}",
        )

    # === 31. user closes the session, then resumes it via /sessions ==
    async with bugs.step("31 close alpha session"):
        # DELETE the session to evict from memory (simulates "close
        # tab" in the UI; the .kohakutr file remains on disk).
        dd = await asyncio.wait_for(
            host.http.delete(f"/api/sessions/active/{graph_a}"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "31 close alpha session returns 200",
            dd.status_code == 200,
            f"{dd.status_code} {dd.text[:300]}",
        )
        # Bravo belonged to the same cluster, so it closed with alpha.
        rr = await asyncio.wait_for(
            host.http.delete(f"/api/sessions/active/agents/{b_id}"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "31 bravo closed with alpha",
            rr.status_code == 404,
            f"{rr.status_code} {rr.text[:300]}",
        )
        for label, url in (("alpha", chat_url_a), ("bravo", chat_url_b)):
            async with host.api_ws(url) as ws:
                text, _ = await asyncio.wait_for(
                    _drain_chat(ws, f"to closed {label}"), timeout=OP_TIMEOUT
                )
            bugs.check(
                f"31 a message to closed {label} gets a clear error",
                text.startswith("<ERROR:creature") and "not found" in text,
                f"reply={text!r}",
            )

    # === 32. saved-sessions list + persistence viewer + resume + fork ===
    # This is the persistence layer's user surface: the "Saved" tab in
    # the dashboard lists .kohakutr files, the user clicks one to view
    # a tree of turns, then opts to resume on a worker.  Each substep
    # exercises a different ``routes/persistence/*`` module.
    async with bugs.step("32a saved sessions list"):
        ls = await asyncio.wait_for(
            host.http.get("/api/sessions?refresh=true"), timeout=OP_TIMEOUT
        )
        sessions = ls.json()["sessions"]
        team = sorted((graph_a, graph_b))
        rows = {
            one["name"]: [part["name"] for part in one["parts"]] for one in sessions
        }
        bugs.check(
            "32a the sessions of the team are one row",
            rows.get(team[0]) == team and team[1] not in rows,
            str(rows),
        )
    async with bugs.step("32b saved sessions disk-usage + stats"):
        for path in ("/api/sessions/disk-usage", "/api/sessions/stats"):
            rr = await asyncio.wait_for(host.http.get(path), timeout=OP_TIMEOUT)
            bugs.check(
                f"32b GET {path} 200",
                rr.status_code == 200,
                f"{rr.status_code} {rr.text[:300]}",
            )
    if sessions:
        sid = min(graph_a, graph_b)
        resume_node = "w1" if sid == graph_a else "w2"
        if sid:
            async with bugs.step("32c persistence viewer endpoints"):
                for tail in ("tree", "summary", "turns", "events"):
                    rr = await asyncio.wait_for(
                        host.http.get(f"/api/sessions/{sid}/{tail}"),
                        timeout=OP_TIMEOUT,
                    )
                    bugs.check(
                        f"32c GET /sessions/{sid}/{tail} 200",
                        rr.status_code == 200 and rr.json()["session_name"] == sid,
                        f"{rr.status_code} {rr.text[:200]}",
                    )
                summary = await host.http.get(f"/api/sessions/{sid}/summary")
                bugs.check(
                    "32c the summary is that of the whole team",
                    {"alpha", "bravo"} <= set(summary.json()["agents"]),
                    summary.text[:300],
                )
            async with bugs.step("32d resume saved session on worker"):
                rr = await asyncio.wait_for(
                    host.http.post(
                        f"/api/sessions/{sid}/resume",
                        json={"on_node": resume_node},
                    ),
                    timeout=OP_TIMEOUT * 4,
                )
                bugs.check(
                    "32d resume the saved cluster on its original workers",
                    rr.status_code == 200,
                    f"{rr.status_code} {rr.text[:400]}",
                )
                if rr.status_code == 200:
                    resumed_id = rr.json()["session"]["session_id"]
                    closed = await asyncio.wait_for(
                        host.http.delete(f"/api/sessions/active/{resumed_id}"),
                        timeout=OP_TIMEOUT,
                    )
                    bugs.check(
                        "32d close the newly resumed runtime",
                        closed.status_code == 200,
                        f"{closed.status_code} {closed.text}",
                    )
            async with bugs.step("32e fork saved session"):
                rr = await asyncio.wait_for(
                    host.http.post(
                        f"/api/sessions/{sid}/fork",
                        json={"name": "forked-session", "at_event_id": 1},
                    ),
                    timeout=OP_TIMEOUT * 2,
                )
                bugs.check(
                    "32e fork returns 201",
                    rr.status_code == 201 and rr.json()["fork_point"] == 1,
                    f"{rr.status_code} {rr.text[:400]}",
                )
            async with bugs.step("32f history endpoint"):
                rr = await asyncio.wait_for(
                    host.http.get(f"/api/sessions/{sid}/history"),
                    timeout=OP_TIMEOUT,
                )
                bugs.check(
                    "32f the saved history names its session",
                    rr.status_code == 200 and rr.json()["session_name"] == sid,
                    f"{rr.status_code} {rr.text[:200]}",
                )

    # === 32g. CF-6 — cluster session resume ====================
    # A cluster session is N per-worker ``.kohakutr`` files plus a
    # host-side ``_cluster_links`` set. The pre-CF-6 resume route took
    # one ``on_node`` and pushed one file, silently downgrading the
    # multi-worker cluster to a singleton: no sibling resume, no
    # ``_cluster_links`` rebuild. CF-6's fix accepts a per-member list
    # AND re-issues ``service.connect`` to repopulate the cluster.
    async with bugs.step("32g CF-6 bravo's session is closed with alpha's"):
        # Both members live on disk only; each file names the other member.
        dd = await asyncio.wait_for(
            host.http.delete(f"/api/sessions/active/{graph_b}"),
            timeout=OP_TIMEOUT,
        )
        bugs.check(
            "32g bravo's session no longer runs",
            dd.status_code == 404,
            f"{dd.status_code} {dd.text[:300]}",
        )
    async with bugs.step("32g CF-6 cluster resume rebuilds _cluster_links"):
        # Find both saved sids.  graph_a / graph_b are the engine
        # graph_ids the workers minted; the mirror files on the host
        # use those names verbatim.
        # Lex-smallest is the cluster primary (matches the cluster-fold
        # invariant used everywhere else in the journey).
        primary_sid = min([graph_a, graph_b])
        peer_sid = max([graph_a, graph_b])
        primary_node = "w1" if primary_sid == graph_a else "w2"
        peer_node = "w2" if primary_sid == graph_a else "w1"
        # The mirror writer drains worker session.sync events
        # asynchronously — closing graph_b returns before the worker's
        # last events have been received by the host's
        # ``SessionMirrorWriter`` and checkpointed to disk.  Poll the
        # saved-sessions listing with ``?refresh=true`` (forces an
        # index rebuild) until both member files show up or a
        # generous deadline expires.  This keeps the assertion strict
        # about the contract (both files MUST exist) without flaking
        # on slow-CI runners that need a beat longer than the
        # synchronous DELETE to drain.
        sid_set: set[str] = set()
        sessions: list = []
        has_primary = False
        has_peer = False
        deadline = asyncio.get_event_loop().time() + 10.0
        while asyncio.get_event_loop().time() < deadline:
            ls = await asyncio.wait_for(
                host.http.get("/api/sessions?refresh=true"), timeout=OP_TIMEOUT
            )
            sessions = []
            if ls.status_code == 200:
                body = ls.json()
                sessions = body if isinstance(body, list) else body.get("sessions", [])
            sid_set = {part["name"] for s in sessions for part in s["parts"]}
            has_primary = primary_sid in sid_set
            has_peer = peer_sid in sid_set
            if has_primary and has_peer:
                break
            await asyncio.sleep(0.25)
        bugs.check(
            "CF-6: both cluster member saved files are listed",
            has_primary and has_peer,
            f"saved sids={sid_set!r}; primary={primary_sid!r} peer={peer_sid!r}",
        )
        # POST resume with the full member list — this is the CF-6
        # API surface. Before CF-6 the route ignored ``members`` and
        # only pushed the primary's .kohakutr to ``on_node`` (w1),
        # bravo was never restored, _cluster_links stayed empty.
        rr = await asyncio.wait_for(
            host.http.post(
                f"/api/sessions/{primary_sid}/resume",
                json={
                    "on_node": primary_node,
                    "members": [
                        {"sid": primary_sid, "on_node": primary_node},
                        {"sid": peer_sid, "on_node": peer_node},
                    ],
                },
            ),
            timeout=OP_TIMEOUT * 6,
        )
        bugs.check(
            "CF-6: cluster resume request returns 200",
            rr.status_code == 200,
            f"{rr.status_code} {rr.text[:400]}",
        )
        if rr.status_code == 200:
            body = rr.json()
            # Behavior: the response surfaces BOTH members under
            # cluster_members so the frontend can render the cluster.
            cm = body.get("cluster_members") or []
            cm_nodes = {m.get("on_node") for m in cm}
            bugs.check(
                "CF-6: cluster_members in response covers both workers",
                cm_nodes == {primary_node, peer_node},
                f"cluster_members={cm!r}",
            )
            # Behavior: _cluster_links repopulated post-resume — the
            # cluster is a cluster again, not two singletons. Pre-CF-6
            # this was always 0 after a close/resume cycle. Other clusters have
            # links too, so look for the resumed pair itself.
            links = get_service()._cluster_links
            bugs.check(
                "CF-6: _cluster_links repopulated after cluster resume",
                frozenset((m.get("on_node"), m.get("sid")) for m in cm) in links,
                f"cluster_members={cm!r} links={links!r}",
            )
            # The conversation is back on its worker after two closes and
            # resumes: the last message alpha got before step 31 is there once.
            resumed_sid = body["session"]["session_id"]
            rh = await asyncio.wait_for(
                host.http.get(
                    f"/api/sessions/{resumed_sid}/creatures/alpha/history",
                    params={"stream": "snapshot"},
                ),
                timeout=OP_TIMEOUT,
            )
            messages = rh.json().get("messages", []) if rh.status_code == 200 else []
            bugs.check(
                "CF-6: alpha's conversation survives close and cluster resume",
                [m.get("content") for m in messages].count("alpha after bravo gone")
                == 1,
                f"{rh.status_code} {rh.text[:400]}",
            )

    # === 33. A team over two machines is closed, resumed, and loses a worker ===
    async with bugs.step("33 a spawned team resumes as it was"):
        await _drive_spawned_team(host, w1, cfg_alpha, tmp_path, bugs)

    # === 34. Helpers on other machines are removed once they are done ===
    async with bugs.step("34 a removed helper stays in the session of its team"):
        await _drive_removed_helpers(host, w1, cfg_alpha, tmp_path, bugs)


async def _use_tool(creature, tool: str, /, **args):
    """Have a live creature use a tool; its output, or raise with the error."""
    result = await creature.agent.registry.get_tool(tool).execute(
        args, context=creature.agent.executor._build_tool_context()
    )
    if result.error:
        raise AssertionError(f"{tool}: {result.error}")
    return result.output


async def _was_read(creature, text: str) -> bool:
    """Whether the creature's model gets a message with ``text`` within seconds."""
    for _ in range(300):
        if text in str(creature.agent.controller.conversation.to_messages()):
            return True
        await asyncio.sleep(0.1)
    return False


async def _drive_spawned_team(host, w1, cfg, tmp_path, bugs: _BugLog):
    """A lead on w1 with two children on w3, which is started again meanwhile."""

    def named(worker, name):
        return next(c for c in worker.engine.list_creatures() if c.name == name)

    async def resume(sid, node):
        rr = await host.http.post(
            f"/api/sessions/{sid}/resume", json={"on_node": node}, timeout=60
        )
        bugs.check(f"33 resume on {node}", rr.status_code == 200, rr.text[:400])

    async def joined(worker):
        await host._wait_for(
            lambda: worker.node_id in host.host_engine.alive_clients(), "w3 joins"
        )
        while worker.node_id not in get_service()._record.listed:
            await asyncio.sleep(0.1)

    record = get_service()._record
    async with RealLabWorker("w3", host.lab_ws_url, tmp_path / "w3") as w3:
        await joined(w3)
        rr = await host.http.post(
            "/api/sessions/active/creature",
            json={"config_path": str(cfg), "on_node": "w1", "name": "chief"},
        )
        sid = rr.json()["session_id"]
        chief = named(w1, "chief")
        await _use_tool(chief, "group_channel", action="create", channel="news")
        await _use_tool(
            chief, "group_channel", action="wire", channel="news", direction="both"
        )
        for name, channels in (("far", ["news"]), ("quiet", [])):
            await _use_tool(
                chief,
                "group_add_node",
                config_path=str(cfg),
                name=name,
                machine="w3",
                channels=channels,
            )
        links = set(get_service()._cluster_links)
        await host.http.delete(f"/api/sessions/active/{sid}", timeout=60)
        bugs.check("33 the whole team stops", not w3.engine.list_creatures())

        await resume(sid, "w1")
        chief = named(w1, "chief")
        channels = {name for g in w3.engine.list_graphs() for name in g.channels}
        bugs.check(
            "33 the team is back with its links and no other channel",
            links == set(get_service()._cluster_links) and channels == {"news"},
            f"{links} {get_service()._cluster_links} {channels}",
        )
        await _use_tool(chief, "send_channel", channel="news", message="once more")
        bugs.check(
            "33 the shared channel passes between the machines again",
            await _was_read(named(w3, "far"), "once more"),
        )
        far, quiet = (named(w3, name).graph_id for name in ("far", "quiet"))

    adopt = Terrarium.adopt_session

    def deleting_while_built(graph_id, url, asked, *, ends):
        """The user deletes ``url`` just while a machine builds ``graph_id``."""

        async def built(*args, **kwargs):
            if not asked and graph_id in str((args, kwargs)):
                asked.append(asyncio.create_task(host.http.delete(url, timeout=60)))
                # A deletion ends the building; a stop waits for it.
                if ends:
                    await asyncio.wait_for(asyncio.Event().wait(), 30)
                await asyncio.sleep(0.5)
            return await adopt(*args, **kwargs)

        return patch.object(Terrarium, "adopt_session", built)

    deleted, stopped = [], []
    worker = RealLabWorker("w3", host.lab_ws_url, tmp_path / "w3")
    with deleting_while_built(quiet, f"/api/sessions/{quiet}", deleted, ends=True):
        async with worker as w3:
            await joined(w3)
            # The team comes back by itself, without the one deleted meanwhile.
            await host._wait_for(
                lambda: deleted
                and not record.awaited
                and [one.graph_id for one in w3.engine.list_creatures()] == [far],
                "the child that is left is back",
            )
            rr = await deleted[0]
            bugs.check("33 delete one of them", rr.status_code == 200, rr.text[:300])
            await resume(far, "w3")
            [back] = w3.engine.list_creatures()
            links = get_service()._cluster_links
            bugs.check(
                "33 the child is below the lead again",
                back.parent_creature_id == chief.creature_id
                and frozenset({("w1", sid), ("w3", far)}) in links
                and not record.awaited,
                f"{links} {record.awaited}",
            )
            await _use_tool(chief, "send_channel", channel="news", message="last word")
            bugs.check(
                "33 the channel passes after the restart",
                await _was_read(back, "last word"),
            )

    # The team is stopped just while the child comes back: all of it stops.
    worker = RealLabWorker("w3", host.lab_ws_url, tmp_path / "w3")
    whole = f"/api/sessions/active/{sid}"
    with deleting_while_built(far, whole, stopped, ends=False):
        async with worker as w3:
            await joined(w3)
            await host._wait_for(lambda: stopped, "the child comes back")
            rr = await stopped[0]
            bugs.check("33 stop meanwhile", rr.status_code == 200, rr.text[:300])
            await asyncio.sleep(1)
            left = [*w1.engine.list_creatures(), *w3.engine.list_creatures()]
            names = [one.name for one in left if one.name in ("chief", "far")]
            bugs.check("33 the team is stopped", not names, f"{names}")
            await resume(sid, "w1")
            bugs.check(
                "33 it comes back when it is asked for",
                [one.graph_id for one in w3.engine.list_creatures()] == [far],
            )


async def _drive_removed_helpers(host, w1, cfg, tmp_path, bugs: _BugLog):
    """A lead on w1 has helpers on w4 and removes each when it is done, one of them while
    w4 is away; then the team is stopped, resumed, deleted and restored."""
    record, ours = get_service()._record, set()

    async def ask(method: str, path: str, **args):
        answer = await host.http.request(method, path, timeout=60, **args)
        assert answer.status_code == 200, f"{path}: {answer.text[:400]}"
        return answer.json()

    async def joined(worker):
        while worker.node_id not in record.listed or record.awaited:
            await asyncio.sleep(0.05)

    def names(*workers) -> list[str]:
        return [one.name for w in workers for one in w.engine.list_creatures()]

    async def one_row(when: str, running: bool, count: int, search: str = "") -> None:
        """The team is one row in every list, with ``count`` helpers that left."""
        query = {"limit": 200, "refresh": "true", "search": search}
        rows = (await ask("GET", "/api/sessions", params=query))["sessions"]
        rows = [one for one in rows if one["name"] not in before]
        told = [(one["name"], one["status"]) for one in rows]
        ok = len(told) == 1 and told[0][0] == sid and "helper" in rows[0]["agents"]
        bugs.check(f"34 {when}: one row in the history", ok, f"{told}")
        if running:
            shown = (await ask("GET", "/api/sidebar"))["open"]["rows"]
            shown = [one["runtime_id"] for one in shown if one["runtime_id"] in ours]
            bugs.check(f"34 {when}: one row at the left", shown == [sid], f"{shown}")
        history = await ask("GET", f"/api/sessions/{sid}/history")
        left = [one for one in history["targets"] if one.startswith("helper@")]
        called = {history["names"].get(one) for one in left}
        ok = len(left) == count and called == {"helper"}
        bugs.check(f"34 {when}: who left is in it", ok, f"{history['targets']}")
        for one in left:
            said = await ask("GET", f"/api/sessions/{sid}/history/{one}")
            bugs.check(f"34 {when}: {one} can be read", "all in sync" in str(said))

    async def helper(number: int) -> None:
        await _use_tool(
            chief,
            "group_add_node",
            config_path=str(cfg),
            name="helper",
            machine="w4",
            task=f"look whether all is in sync, {number}",
        )
        made = next(c for c in w4.engine.list_creatures() if c.name == "helper")
        bugs.check("34 a helper answers", await _was_read(made, "all in sync"))
        ours.add(made.graph_id)

    query = {"limit": 200, "refresh": "true"}
    listed = (await ask("GET", "/api/sessions", params=query))["sessions"]
    before = {one["name"] for one in listed}
    async with RealLabWorker("w4", host.lab_ws_url, tmp_path / "w4") as w4:
        await joined(w4)
        how = {"config_path": str(cfg), "on_node": "w1", "name": "chief"}
        made = await ask("POST", "/api/sessions/active/creature", json=how)
        sid = made["session_id"]
        ours.add(sid)
        chief = next(c for c in w1.engine.list_creatures() if c.graph_id == sid)
        for number in (1, 2):
            await helper(number)
            await _use_tool(chief, "group_remove_node", creature_id="helper")
            await one_row(f"round {number}", True, number)
        await helper(3)
    await host._wait_for(lambda: "w4" in record.left, "w4 counts as away")
    await _use_tool(chief, "group_remove_node", creature_id="helper")
    await one_row("removed while its machine is away", True, 3)

    async with RealLabWorker("w4", host.lab_ws_url, tmp_path / "w4") as w4:
        await joined(w4)
        await host._wait_for(lambda: not names(w4), "w4 removes it too")
        await one_row("its machine is back", True, 3)
        await ask("DELETE", f"/api/sessions/active/{sid}")
        await one_row("stopped", False, 3)
        await one_row("searched", False, 3, search="sync")
        how = {"on_node": "w1"}
        await ask("POST", f"/api/sessions/{sid}/resume", json=how)
        running = [one.graph_id for one in w1.engine.list_creatures()]
        ok = sid in running and not names(w4)
        bugs.check("34 a resume starts nobody who was removed", ok, f"{names(w4)}")
        await one_row("resumed", True, 3)

        def files(folder: str) -> set[str]:
            """Which of the sessions of the team have a file in ``folder``."""
            there = {one.stem for one in (tmp_path / folder).glob("*.kohakutr")}
            return there & ours

        async def delete() -> dict:
            await ask("DELETE", f"/api/sessions/{sid}")
            bugs.check("34 deleted with its team", not files("host-sessions/mirror"))
            rows = (await ask("GET", "/api/sessions", params=query))["sessions"]
            rows = [one["name"] for one in rows if one["name"] not in before]
            bugs.check("34 no row is left of a deleted team", not rows, f"{rows}")
            deleted = (await ask("GET", "/api/sessions/deleted"))["items"]
            return {"ids": [deleted[0]["id"]]}

        await ask("DELETE", f"/api/sessions/active/{sid}")
        back = await ask("POST", "/api/sessions/deleted/restore", json=await delete())
        bugs.check("34 restored", back["restored"][0]["name"] == sid, f"{back}")
        await one_row("restored", False, 3)
        bugs.check("34 w4 kept what can come back", files("w4") == ours - {sid})
        await ask("POST", "/api/sessions/deleted/delete", json=await delete())
        bugs.check("34 deleted for good on w4 too", not files("w4"), f"{files('w4')}")
