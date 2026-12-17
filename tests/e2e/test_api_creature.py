"""E2E journey — HTTP+WS single-creature usage.

This is the *whole project* exercised the way the real Vue frontend
drives a creature: a real :func:`create_app` FastAPI app, a real
:class:`LocalTerrariumService` over a real :class:`Terrarium`
installed via :func:`api.deps.set_service`, driven through
``fastapi.testclient.TestClient`` over both HTTP and WebSocket.

The ONLY seam is the LLM — both ``create_llm_provider`` bind points
(``bootstrap.llm`` and ``bootstrap.agent_init``) are monkeypatched to
a deterministic :class:`ScriptedLLM`. Engine, session stores, on-disk
``.kohakutr`` persistence, the WS attach loop, tool execution, branch
bookkeeping — everything else runs for real.

Each ``TestApiCreatureJourney`` method is ONE fat journey: a single
function that runs an entire user session in sequence, asserting the
observable state at every milestone. The call sequence mirrors
``src/kohakuterrarium-frontend/src/utils/api.js``:

* :meth:`test_chat_and_settings_journey` — ``agentAPI.create`` →
  ``sessionAPI.listActive`` / ``getActive`` → the
  ``/ws/sessions/.../chat`` attach (multi-turn stream + a tool-call
  turn) → ``terrariumAPI.switchCreatureModel`` /
  ``moduleAPI.toggle`` (plugin, then a tool) / ``terrariumAPI.patchScratchpad`` →
  ``terrariumAPI.interruptCreature`` → ``terrariumAPI.getHistory`` →
  ``agentAPI.regenerate`` / ``agentAPI.editMessage`` +
  ``creature_branches`` → ``sessionAPI.stopActive`` → an external
  creature (a package-bound harness) chatting over WS, switching within
  its bound backend, refusing another provider and refusing regenerate.
* :meth:`test_persistence_and_resume_journey` — run a turn so the
  ``.kohakutr`` fills → ``sessionAPI.list`` → ``getHistoryIndex`` /
  ``getHistory`` → ``sessionAPI.getTurns`` / ``getEvents`` →
  ``sessionAPI.stopActive`` → ``sessionAPI.resume`` →
  ``sessionAPI.delete``.
"""

import io
import os
import sys
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.builtins.kt_ui.inline_state import block_ids

from tests.unit._fakes.package_backend import HARNESS_SOURCE, install_harness_package

pytestmark = pytest.mark.timeout(60)

# Deterministic assistant replies. ScriptedLLM consumes the next
# unused entry per LLM call, respecting ``match`` against the last
# user message. A plain creature turn = one LLM call; a turn that
# emits a tool call = two (the call, then the post-tool continuation).
_REPLY_GREET = "Hello, I am the scripted e2e creature."
_REPLY_FOLLOWUP = "Here is my second scripted answer."
_TOOL_CALL = (
    "[/scratchpad]@@action=set\n@@key=topic\n@@value=e2e-journey\n[scratchpad/]"
)
_REPLY_AFTER_TOOL = "I stored the topic in the scratchpad."
# A slow reply — the provider yields it one char at a time with a
# per-chunk delay, so the turn stays in flight long enough for the
# journey to fire an interrupt over HTTP before it completes.
_REPLY_SLOW = "x" * 200
# Send-now leg: a slow turn to queue behind, then a paced reply for the
# promoted queued message so the other queued input can be cancelled
# while that turn is still running.
_REPLY_SENDNOW_SLOW = "z" * 100
_REPLY_SENDNOW_ANSWER = "Second queued message answered."
_REPLY_TRACE = "Live trace turn observed."
_REPLY_RENAMED = "Reply after the rename."
_REPLY_SECOND_APP = "Second app instance reply."
_INLINE_BLOCK = '<ui><state tip={10}/><slider bind="tip" min={0} max={30}/></ui>'
_REPLY_INLINE = f"Pick a tip:\n\n{_INLINE_BLOCK}"

# ``input: cli`` is what most real creatures declare (it is also the default);
# a server-managed creature must still never read the server's stdin.
_CREATURE_CONFIG = """\
name: alice
system_prompt: "You are a deterministic e2e-test creature."
tool_format: bracket
input:
  type: cli
output:
  type: stdout
tools:
  - name: scratchpad
    type: builtin
"""


_EXTERNAL_CONFIG = """\
name: harness
system_prompt: "You are driven by an external harness."
llm_profile: fakeh/h-1
input:
  type: none
output:
  type: stdout
"""

# A harness that thinks, runs one built-in tool, then answers with its model.
_E2E_HARNESS_SOURCE = HARNESS_SOURCE + """

class E2EHarness(ScriptedExternalCreature):
    async def open_harness(self):
        self.current_model = self.llm.model

    async def set_model(self, model, options):
        self.current_model = model

    async def run_turn(self, inputs):
        self.received.append(list(inputs))
        text = " ".join(item.text for item in inputs)
        await self.host.emit_thought("considering")
        await self.host.emit_activity(
            "tool_start", {"id": "1", "name": "web_search", "args": {"q": text}}
        )
        await self.host.emit_activity(
            "tool_done", {"id": "1", "name": "web_search", "output": "3 results"}
        )
        await self.host.emit_text(f"harness[{self.current_model}]: {text}")
"""


# ── fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def scripted_llm(monkeypatch: pytest.MonkeyPatch) -> ScriptedLLM:
    """Replace the live LLM provider at BOTH bind points.

    ``bootstrap.llm.create_llm_provider`` is the canonical factory;
    ``bootstrap.agent_init`` imports it by name, so without the second
    patch the agent-init path would still reach a real provider.
    """
    llm = ScriptedLLM(
        [
            ScriptEntry(_REPLY_GREET, match="hello creature"),
            ScriptEntry(_REPLY_FOLLOWUP, match="second question"),
            ScriptEntry(_TOOL_CALL, match="use the scratchpad"),
            ScriptEntry(_REPLY_AFTER_TOOL, match="topic"),
            ScriptEntry(
                _REPLY_SLOW, match="long turn", chunk_size=1, delay_per_chunk=0.05
            ),
            ScriptEntry(
                _REPLY_SENDNOW_SLOW,
                match="send now turn",
                chunk_size=1,
                delay_per_chunk=0.05,
            ),
            ScriptEntry(
                _REPLY_SENDNOW_ANSWER,
                match="queued second",
                chunk_size=4,
                delay_per_chunk=0.1,
            ),
            ScriptEntry("Edited turn completed.", match="replacement after interrupt"),
            ScriptEntry(_REPLY_TRACE, match="trace turn"),
            ScriptEntry(_REPLY_RENAMED, match="after rename"),
            ScriptEntry(_REPLY_SECOND_APP, match="second app turn"),
            ScriptEntry(_REPLY_INLINE, match="inline ui turn"),
            # Persistence journey + regenerate/edit fall through to the
            # generic tail entry below.
            ScriptEntry(_REPLY_GREET),
        ]
    )

    def _fake_create(config, selector=None):
        return llm

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    return llm


@pytest.fixture
def creature_dir(tmp_path: Path) -> Path:
    """Write a minimal but real on-disk creature config directory."""
    cdir = tmp_path / "alice"
    cdir.mkdir()
    (cdir / "config.yaml").write_text(_CREATURE_CONFIG, encoding="utf-8")
    return cdir


_CONSOLE_LINE = "typed at the server console\n"


@pytest.fixture
def server_console(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """The server process's stdin, holding one line a terminal user typed."""
    console = io.StringIO(_CONSOLE_LINE)
    monkeypatch.setattr(sys, "stdin", console)
    return console


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scripted_llm: ScriptedLLM,
    server_console: io.StringIO,
) -> Iterator[TestClient]:
    """A TestClient over a real ``create_app()`` with a real service.

    ``KT_SESSION_DIR`` is redirected at ``tmp_path`` so persistence
    (saved-session list / resume / on-disk history) reads and writes
    the same isolated directory the engine saves into. ``set_service``
    snapshot/restore is handled by ``isolate_global_state`` (autouse),
    but we still explicitly reset to ``None`` after each journey.
    """
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
    # The model-switch journey flips the creature to ``openai/gpt-5.4-nano``;
    # the provider builder checks ``OPENAI_API_KEY`` before returning,
    # so without a value the switch raises ValueError -> 400.  The
    # ScriptedLLM intercepts the actual ``chat()`` call so this key is
    # never used over the wire — it just unblocks the provider build.
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-used")

    engine = Terrarium(session_dir=str(session_dir))
    service = LocalTerrariumService(engine)
    set_service(service)

    app = create_app()
    # ``with TestClient`` runs the lifespan — startup attaches the
    # runtime-graph prompt, shutdown drives ``engine.shutdown()``.
    with TestClient(app) as test_client:
        yield test_client

    set_service(None)


# ── WS helpers ────────────────────────────────────────────────────────


def _stream_turn(ws, message: str) -> tuple[str, list[dict]]:
    """Send one user input over an attached IO WebSocket and collect
    the streamed assistant text + every activity frame, stopping at the
    post-turn ``idle`` frame."""
    ws.send_json({"type": "input", "content": message})
    chunks: list[str] = []
    activities: list[dict] = []
    while True:
        frame = ws.receive_json()
        ftype = frame.get("type")
        if ftype == "text":
            chunks.append(frame["content"])
        elif ftype == "activity":
            activities.append(frame)
        elif ftype == "idle":
            break
        elif ftype == "error":
            raise AssertionError(f"WS chat error frame: {frame!r}")
    return "".join(chunks), activities


def _receive_until(ws, frame_type: str, limit: int = 50) -> dict:
    """Read frames until one of ``frame_type`` arrives (bounded)."""
    for _ in range(limit):
        frame = ws.receive_json()
        if frame.get("type") == frame_type:
            return frame
    raise AssertionError(f"no {frame_type} frame within {limit} frames")


def _snapshot_messages(client: TestClient, session_id: str, creature: str) -> list:
    """Conversation messages via the paged history's ``snapshot`` stream.

    The default ``events`` stream carries the event log only; the frontend reads
    messages from the snapshot stream (``historyPageByTab``).
    """
    resp = client.get(
        f"/api/sessions/{session_id}/creatures/{creature}/history",
        params={"stream": "snapshot"},
    )
    assert resp.status_code == 200
    return resp.json()["messages"]


# ── journeys ──────────────────────────────────────────────────────────


class TestApiCreatureJourney:
    """Fat end-to-end journeys over the real HTTP + WS API surface."""

    def test_chat_and_settings_journey(
        self,
        client: TestClient,
        creature_dir: Path,
        scripted_llm: ScriptedLLM,
        server_console: io.StringIO,
    ) -> None:
        """One whole UI session: create → list → multi-turn WS chat →
        tool-call turn → settings round-trip → interrupt → history →
        branch (regenerate + edit) → delete."""
        # 1. POST create a creature session (frontend: agentAPI.create).
        #    The frontend ALWAYS sends a generated display name
        #    (utils/randomName.js) — spawning named is the real path,
        #    and it is what regressed: the engine's autosession attached
        #    the SessionOutput recorder BEFORE the display name applied,
        #    so agent events were keyed under the config name while the
        #    chat WS + history used the display name.
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir), "name": "warm-ember"},
        )
        assert resp.status_code == 200
        created = resp.json()
        assert created["status"] == "running"
        session_id = created["session_id"]
        creature_id = created["agent_id"]
        assert session_id and creature_id

        # 2. GET it appears in the canonical active-session list, and
        #    the unified getter resolves it by creature_id too.
        resp = client.get("/api/sessions/active")
        assert resp.status_code == 200
        assert [s["session_id"] for s in resp.json()] == [session_id]

        resp = client.get(f"/api/sessions/active/{creature_id}")
        assert resp.status_code == 200
        assert resp.json()["session_id"] == session_id

        # 3. Open the IO WebSocket and stream a MULTI-turn conversation.
        #    Each scripted reply must stream back frame by frame.
        ws_url = f"/ws/sessions/{session_id}/creatures/{creature_id}/chat"
        with client.websocket_connect(ws_url) as ws:
            info = ws.receive_json()
            assert info["activity_type"] == "session_info"
            assert info["agent_name"] == "warm-ember"

            reply_one, _ = _stream_turn(ws, "hello creature")
            assert reply_one == _REPLY_GREET

            reply_two, _ = _stream_turn(ws, "second question please")
            assert reply_two == _REPLY_FOLLOWUP

            # 4. A turn that emits a tool call — the scratchpad write
            #    must execute and its result must surface in the stream
            #    as a ``tool_done`` activity, and the post-tool reply
            #    must stream back.
            reply_tool, activities = _stream_turn(ws, "use the scratchpad now")
            assert reply_tool == _REPLY_AFTER_TOOL
            tool_done = [a for a in activities if a.get("activity_type") == "tool_done"]
            assert tool_done, f"no tool_done activity in {activities!r}"
            done = tool_done[0]
            # The activity ``name`` is the job label (tool name + a
            # short job-id suffix), e.g. ``scratchpad[d72b8c]``.
            assert done["name"].startswith("scratchpad")
            # The scratchpad tool reported the key it set.
            assert "topic" in str(done.get("result") or done.get("output") or "")

        assert scripted_llm.call_count == 4  # 3 turns + 1 post-tool call
        # The only user turns are the ones sent over the chat WS: the
        # server console line was never read, so it never became a turn.
        assert [
            m["content"]
            for m in _snapshot_messages(client, session_id, creature_id)
            if m.get("role") == "user"
            and not m["content"].startswith("[Tool batch completed]")
        ] == ["hello creature", "second question please", "use the scratchpad now"]
        assert server_console.read() == _CONSOLE_LINE

        # The tool's side effect is observable on the scratchpad GET.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/scratchpad"
        )
        assert resp.status_code == 200
        assert resp.json().get("topic") == "e2e-journey"

        # 5. Per-creature settings round-trip — change, then read back.
        # (5a, the model switch, runs at the END of the journey — it
        # replaces the scripted provider with a real one, so every
        # chat-driven leg must come before it. The old ordering made
        # all post-switch turns silently hollow.)

        # 5b. Plugin toggle (frontend: terrariumAPI.togglePlugin). The
        #     ``budget`` catalog plugin is registered disabled-but-
        #     available on every creature; flip it on and read back.
        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/plugins")
        assert resp.status_code == 200
        plugins = {p["name"]: p for p in resp.json()}
        assert "budget" in plugins
        assert plugins["budget"]["enabled"] is False

        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/plugins/budget/toggle",
            json={"enabled": True},
        )
        assert resp.status_code == 200
        assert resp.json() == {"plugin": "budget", "enabled": True}

        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/plugins")
        assert resp.status_code == 200
        assert {p["name"]: p["enabled"] for p in resp.json()}["budget"] is True

        # 5b'. Tool switch (frontend: moduleAPI.list / moduleAPI.toggle).
        #      Every tool is a module with its origin; toggling one turns
        #      it off for this creature and drops it from the system prompt.
        modules_url = f"/api/sessions/{session_id}/creatures/{creature_id}/modules"
        prompt_url = f"/api/sessions/{session_id}/creatures/{creature_id}/system-prompt"
        resp = client.get(modules_url)
        assert resp.status_code == 200
        tools = {m["name"]: m for m in resp.json()["modules"] if m["type"] == "tool"}
        assert tools["scratchpad"]["enabled"] is True
        assert tools["scratchpad"]["origin"] == {
            "kind": "builtin",
            "name": "",
            "label": "builtin",
        }
        assert "`scratchpad`" in client.get(prompt_url).json()["text"]
        resp = client.post(f"{modules_url}/tool/scratchpad/toggle")
        assert resp.status_code == 200
        assert resp.json() == {"name": "scratchpad", "enabled": False, "warning": ""}
        resp = client.get(modules_url)
        tools = {m["name"]: m for m in resp.json()["modules"] if m["type"] == "tool"}
        assert tools["scratchpad"]["enabled"] is False
        assert "`scratchpad`" not in client.get(prompt_url).json()["text"]
        assert client.post(f"{modules_url}/tool/no_such_tool/toggle").status_code == 404
        resp = client.post(f"{modules_url}/tool/scratchpad/toggle")
        assert resp.json()["enabled"] is True
        assert "`scratchpad`" in client.get(prompt_url).json()["text"]

        # 5c. Scratchpad patch (frontend: terrariumAPI.patchScratchpad).
        resp = client.patch(
            f"/api/sessions/{session_id}/creatures/{creature_id}/scratchpad",
            json={"updates": {"focus": "e2e testing"}},
        )
        assert resp.status_code == 200
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/scratchpad"
        )
        assert resp.status_code == 200
        sp = resp.json()
        assert sp.get("focus") == "e2e testing"
        # The earlier tool-set key is still present — patch is additive.
        assert sp.get("topic") == "e2e-journey"

        # 5d. The per-creature state surface (frontend: the inspector
        #     panels). These all read straight off the live ``Agent``:
        #     system prompt, working dir, triggers, env, native tools.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/system-prompt"
        )
        assert resp.status_code == 200
        # ``alice``'s config declares this exact system prompt line.
        assert "deterministic e2e-test creature" in resp.json()["text"]

        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/working-dir"
        )
        assert resp.status_code == 200
        original_pwd = resp.json()["pwd"]
        assert original_pwd  # the engine resolved a concrete cwd

        # PUT a fresh working dir — ``creature_dir`` is a real directory.
        new_pwd = str(creature_dir)
        resp = client.put(
            f"/api/sessions/{session_id}/creatures/{creature_id}/working-dir",
            json={"path": new_pwd},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "saved"
        assert body["pwd"] == str(Path(new_pwd).resolve())
        # The GET now reports the switched dir.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/working-dir"
        )
        assert resp.json()["pwd"] == str(Path(new_pwd).resolve())
        # A non-existent path is a clean 400 — workspace.set rejects it.
        resp = client.put(
            f"/api/sessions/{session_id}/creatures/{creature_id}/working-dir",
            json={"path": str(creature_dir / "nope")},
        )
        assert resp.status_code == 400
        # ``/env`` resolves the same cwd as ``/working-dir``.
        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/env")
        assert resp.status_code == 200
        assert resp.json()["pwd"] == str(Path(new_pwd).resolve())

        # No triggers were installed on this creature → empty list.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/triggers"
        )
        assert resp.status_code == 200
        assert resp.json() == []

        # Native-tool inventory — ``alice`` runs in text tool-call mode
        # with only the ``scratchpad`` builtin, so no provider-native
        # tools are listed.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}" "/native-tool-options"
        )
        assert resp.status_code == 200
        assert resp.json() == {"tools": []}

        # 5e. Slash command surface (frontend: the macro shell / command
        #     palette). The ``status`` builtin user command reads live
        #     off the ``Agent`` — its output must carry the creature's
        #     real name and the live model identifier set in 5a.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/command",
            json={"command": "status", "args": ""},
        )
        assert resp.status_code == 200
        cmd_body = resp.json()
        assert cmd_body["command"] == "status"
        assert cmd_body["success"] is True
        # The status command reads live off the Agent — the creature's
        # DISPLAY name (applied at spawn) appears in its output.
        assert "warm-ember" in cmd_body["output"]
        # It also reports the live conversation message count — three
        # streamed turns + one post-tool round produced a non-empty
        # conversation, so "Messages" is well above zero.
        assert "Messages" in cmd_body["output"]
        # An unknown command is a clean 400.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/command",
            json={"command": "definitely-not-a-command", "args": ""},
        )
        assert resp.status_code == 400

        # 5f. Jobs surface (frontend: the running-jobs panel). The
        #     creature is idle between turns, so its job list is empty,
        #     and stopping a non-existent job id is a clean 404.
        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/jobs")
        assert resp.status_code == 200
        assert resp.json() == []
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/tasks/ghost_job_404/stop"
        )
        assert resp.status_code == 404

        # 6. Interrupt a turn via the API — open a fresh WS, fire a slow
        #    turn (~10s of char-by-char streaming), then POST interrupt
        #    as soon as the turn is processing. The turn must end
        #    cleanly: an ``interrupt`` activity then an ``idle``, and
        #    the slow reply must NOT have fully landed.
        with client.websocket_connect(ws_url) as ws:
            ws.receive_json()  # session_info
            ws.send_json({"type": "input", "content": "long turn now"})
            # Wait for the turn to actually be in flight before the
            # interrupt — ``processing_start`` is the engine's signal
            # that the controller loop has begun.
            started = False
            # Bounded, with room for one plugin_hook_timing activity per enabled plugin.
            for _ in range(20):
                frame = ws.receive_json()
                if frame.get("type") == "processing_start":
                    started = True
                    break
                if frame.get("type") in {"idle", "error"}:
                    break
            assert started, "slow turn never reached processing_start"

            resp = client.post(
                f"/api/sessions/{session_id}/creatures/{creature_id}/interrupt"
            )
            assert resp.status_code == 200
            assert resp.json() == {"status": "interrupted"}

            # The stop acknowledgement is the edit boundary; no polling or sleep.
            stopped = client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history"
            ).json()
            assert stopped["is_processing"] is False
            target = next(
                e
                for e in stopped["events"]
                if e.get("type") == "user_message"
                and e.get("content") == "long turn now"
            )
            replacement_parts = [
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,YQ=="},
                    "meta": {"source_name": "kept.png"},
                },
                {
                    "type": "text",
                    "text": "replacement after interrupt",
                    "vendor": "keep",
                },
                {
                    "type": "file",
                    "file": {
                        "name": "kept.txt",
                        "content": "e2e bytes",
                        "is_inline": True,
                    },
                },
            ]
            edited = client.post(
                f"/api/sessions/{session_id}/creatures/{creature_id}/messages/0/edit",
                json={
                    "content": replacement_parts,
                    "request_id": "m1b-e2e-edit",
                    "target": {
                        key: target[key]
                        for key in ("event_id", "turn_index", "branch_id")
                    },
                },
            )
            assert edited.status_code == 200, edited.text
            assert edited.json()["request_id"] == "m1b-e2e-edit"
            assert edited.json()["execution_error"] is None
            edit_events = client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history"
            ).json()["events"]
            assert (
                next(
                    event
                    for event in edit_events
                    if event.get("type") == "user_message"
                    and event.get("request_id") == "m1b-e2e-edit"
                )["content"]
                == replacement_parts
            )
            assert (
                next(
                    event
                    for event in edit_events
                    if event.get("event_id") == target["event_id"]
                )
                == target
            )
            replayed = _snapshot_messages(client, session_id, creature_id)
            assert replayed[-1]["content"] == "Edited turn completed."
            for message in replayed:
                for call in message.get("tool_calls") or []:
                    assert call["function"]["name"] == "scratchpad"

            saw_interrupt = False
            collected = ""
            while True:
                frame = ws.receive_json()
                ftype = frame.get("type")
                if ftype == "text":
                    collected += frame.get("content", "")
                elif ftype == "activity" and (
                    frame.get("activity_type") == "interrupt"
                ):
                    saw_interrupt = True
                elif ftype == "idle":
                    break
            assert saw_interrupt, "interrupt activity never surfaced on the WS"
            # Clean cancellation: the 200-char slow reply was cut short.
            assert collected != _REPLY_SLOW

        # 6.1 Send now with an event id — promotes only the clicked queued
        #     message to open the next turn while the other queued input
        #     stays cancellable.
        with client.websocket_connect(ws_url) as ws:
            ws.receive_json()  # session_info
            ws.send_json({"type": "input", "content": "send now turn"})
            started = False
            for _ in range(40):
                frame = ws.receive_json()
                if frame.get("type") == "processing_start":
                    started = True
                    break
            assert started, "send-now slow turn never reached processing_start"

            ws.send_json(
                {
                    "type": "input",
                    "content": "queued first",
                    "event_id": "e2e-queued-first",
                }
            )
            ws.send_json(
                {
                    "type": "input",
                    "content": "queued second",
                    "event_id": "e2e-queued-second",
                }
            )
            queued_ids = []
            while len(queued_ids) < 2:
                frame = ws.receive_json()
                if frame.get("type") == "input_queued":
                    queued_ids.append(frame.get("event_id"))
            assert queued_ids == ["e2e-queued-first", "e2e-queued-second"]

            resp = client.post(
                f"/api/sessions/{session_id}/creatures/{creature_id}/interrupt",
                params={"event_id": "e2e-queued-second"},
            )
            assert resp.status_code == 200
            assert resp.json() == {"status": "interrupted", "promoted": True}

            # The promoted message opens the next turn; the first queued
            # message still acks cancelled while that turn runs.
            saw_processing_start = False
            for _ in range(120):
                frame = ws.receive_json()
                if frame.get("type") == "processing_start":
                    saw_processing_start = True
                    break
            assert saw_processing_start, "promoted turn never reached processing_start"

            ws.send_json({"type": "input_cancel", "event_id": "e2e-queued-first"})
            ack = None
            chunks = []
            while True:
                frame = ws.receive_json()
                ftype = frame.get("type")
                if ftype == "text":
                    chunks.append(frame.get("content", ""))
                elif ftype == "input_cancel_ack":
                    ack = frame
                elif ftype in ("idle", "processing_end"):
                    break
                elif ftype == "error":
                    raise AssertionError(f"WS chat error frame: {frame!r}")
            assert ack is not None and ack.get("event_id") == "e2e-queued-first"
            assert ack.get("status") == "cancelled"
            assert "".join(chunks) == _REPLY_SENDNOW_ANSWER

        # The promoted turn opened with the second queued message; the
        # cancelled first one never became a turn.
        sendnow_messages = _snapshot_messages(client, session_id, creature_id)
        sendnow_users = [
            m.get("content") for m in sendnow_messages if m.get("role") == "user"
        ]
        assert "queued second" in sendnow_users
        assert "queued first" not in sendnow_users
        assert _REPLY_SENDNOW_ANSWER in " ".join(
            m.get("content", "")
            for m in sendnow_messages
            if isinstance(m.get("content"), str)
        )

        # 6.5 Live trace — the inspect-mode event stream. BOTH name
        #     shapes the frontend uses must resolve the live store: the
        #     graph id (live session URLs) and the saved-file stem (the
        #     session viewer). While subscribed, a chat turn must push
        #     live ``event`` frames keyed under the DISPLAY name.
        with client.websocket_connect(
            f"/ws/sessions/{creature_id}/events"
        ) as events_ws_stem:
            hello = events_ws_stem.receive_json()
            assert hello.get("type") == "subscribed", hello
        with client.websocket_connect(f"/ws/sessions/{session_id}/events") as events_ws:
            hello = events_ws.receive_json()
            assert hello.get("type") == "subscribed", hello
            with client.websocket_connect(ws_url) as ws:
                ws.receive_json()  # session_info
                reply_trace, _ = _stream_turn(ws, "trace turn please")
                assert reply_trace == _REPLY_TRACE
            live_keys = []
            for _ in range(3):
                frame = events_ws.receive_json()
                assert frame.get("type") == "event", frame
                live_keys.append(frame.get("key", ""))
            assert all(k.startswith("warm-ember:") for k in live_keys), live_keys

        # 7. GET history — the turns we streamed are recorded; the
        #    interrupted slow reply did NOT fully land.
        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/history")
        assert resp.status_code == 200
        history = resp.json()
        messages = _snapshot_messages(client, session_id, creature_id)
        roles = [m.get("role") for m in messages]
        assert roles.count("user") >= 3
        joined = " ".join(
            m.get("content", "") if isinstance(m.get("content"), str) else ""
            for m in messages
        )
        assert "hello creature" in joined
        assert _REPLY_GREET in joined
        assert _REPLY_FOLLOWUP in joined
        assert _REPLY_SLOW not in joined  # interrupted before completion

        # 7.1 The SAME history must resolve by DISPLAY NAME (the
        #     frontend keys chat tabs off the name) and its event log
        #     must contain the full agent-side record — not just the
        #     user's prompts. These exact types vanishing is the
        #     "chat is empty after the turn finishes" regression.
        resp = client.get(f"/api/sessions/{session_id}/creatures/warm-ember/history")
        assert resp.status_code == 200
        by_name = resp.json()
        assert len(_snapshot_messages(client, session_id, "warm-ember")) == len(
            messages
        )
        event_types = {e.get("type") for e in by_name["events"]}
        for required in (
            "user_input",
            "processing_start",
            "text_chunk",
            "tool_call",
            "tool_result",
            "processing_end",
        ):
            assert required in event_types, (
                f"{required!r} missing from history events — agent-side "
                f"events are not being recorded under the display name; "
                f"got {sorted(event_types)}"
            )
        chunk_text = "".join(
            e.get("content", "")
            for e in by_name["events"]
            if e.get("type") == "text_chunk"
        )
        assert _REPLY_GREET in chunk_text

        # 8. Branch bookkeeping — regenerate the tail then edit a user
        #    message. Both open new branches at their turn; the history
        #    event log records multiple branch_ids for the same turn.
        events_before = history["events"]
        turn1_branches_before = {
            e.get("branch_id")
            for e in events_before
            if e.get("turn_index") == 1 and e.get("branch_id") is not None
        }
        assert turn1_branches_before == {1}

        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/regenerate",
            json={"turn_index": 1},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"

        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/history")
        assert resp.status_code == 200
        events_after_regen = resp.json()["events"]
        turn1_branches = {
            e.get("branch_id")
            for e in events_after_regen
            if e.get("turn_index") == 1 and e.get("branch_id") is not None
        }
        # Regenerate opened a second branch on turn 1.
        assert turn1_branches == {1, 2}

        # Edit the first user message and re-run — opens yet another
        # branch on turn 1 and the edited text becomes the live user
        # message (frontend: agentAPI.editMessage with turn_index).
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}" "/messages/1/edit",
            json={"content": "edited hello creature", "turn_index": 1},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"

        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/history")
        assert resp.status_code == 200
        edited_history = resp.json()
        turn1_branches = {
            e.get("branch_id")
            for e in edited_history["events"]
            if e.get("turn_index") == 1 and e.get("branch_id") is not None
        }
        assert turn1_branches == {1, 2, 3}
        edited_messages = _snapshot_messages(client, session_id, creature_id)
        live_user = [m for m in edited_messages if m.get("role") == "user"]
        assert any(
            "edited hello creature" in (m.get("content") or "") for m in live_user
        )

        # 8.5 Rename the live creature (frontend: agentAPI.rename), run
        #     another turn, and read history under the NEW display name.
        #     The rename must retarget the live event recorder too.
        resp = client.post(
            f"/api/sessions/active/agents/{creature_id}/rename",
            json={"name": "calm-river"},
        )
        assert resp.status_code == 200
        with client.websocket_connect(ws_url) as ws:
            info = ws.receive_json()
            assert info["agent_name"] == "calm-river"
            reply_renamed, _ = _stream_turn(ws, "after rename please")
            assert reply_renamed == _REPLY_RENAMED
        resp = client.get(f"/api/sessions/{session_id}/creatures/calm-river/history")
        assert resp.status_code == 200
        renamed_history = resp.json()
        renamed_msgs = " ".join(
            m.get("content", "") if isinstance(m.get("content"), str) else ""
            for m in _snapshot_messages(client, session_id, "calm-river")
        )
        assert _REPLY_RENAMED in renamed_msgs
        renamed_chunks = "".join(
            e.get("content", "")
            for e in renamed_history["events"]
            if e.get("type") == "text_chunk"
        )
        assert _REPLY_RENAMED in renamed_chunks

        # 5a (deferred). Model switch — LAST chat-affecting op: it
        #     swaps the scripted provider for a real one, so it must
        #     not run before the chat-driven legs above.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/model",
            json={"model": "openai/gpt-5.4-nano"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "switched", "model": "openai/gpt-5.4-nano"}
        resp = client.get(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert resp.json()["creatures"][0]["llm_name"] == "openai/gpt-5.4-nano"

        # 9. DELETE the session — it leaves the active list, the
        #    ``.kohakutr`` survives on disk, and the saved-sessions list
        #    (what the frontend shows after a page reload) contains it.
        resp = client.delete(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert resp.json() == {"status": "stopped"}
        assert client.get("/api/sessions/active").json() == []

        session_dir = creature_dir.parent / "sessions"
        on_disk = sorted(p.name for p in session_dir.glob("*.kohakutr"))
        assert f"{creature_id}.kohakutr" in on_disk, on_disk
        resp = client.get("/api/sessions")
        assert resp.status_code == 200
        saved = resp.json()["sessions"]
        assert any(
            s.get("filename", "").startswith(creature_id) for s in saved
        ), f"closed session missing from saved list: {saved!r}"

        # 9b. External creature — a package binds its backend to an
        #     external harness class; choosing that backend's model builds
        #     the harness creature, which the same UI surface drives.
        install_harness_package(
            Path(os.environ["KT_CONFIG_DIR"]),
            source=_E2E_HARNESS_SOURCE,
            creature_class="E2EHarness",
            exclusive_models=True,
            locked_creature=True,
        )
        rows = client.get("/api/settings/models").json()
        owners = {r["exclusive_to"] for r in rows if r["provider"] == "fakeh"}
        assert len(owners) == 1 and owners.pop().endswith(":E2EHarness")
        assert all(r["exclusive_to"] is None for r in rows if r["provider"] != "fakeh")
        ext_dir = creature_dir.parent / "harness"
        ext_dir.mkdir()
        (ext_dir / "config.yaml").write_text(_EXTERNAL_CONFIG, encoding="utf-8")
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(ext_dir), "name": "far-harness"},
        )
        assert resp.status_code == 200, resp.text
        ext_sid = resp.json()["session_id"]
        ext_cid = resp.json()["agent_id"]
        ext_base = f"/api/sessions/{ext_sid}/creatures/{ext_cid}"
        with client.websocket_connect(
            f"/ws/sessions/{ext_sid}/creatures/{ext_cid}/chat"
        ) as ws:
            info = ws.receive_json()
            assert info["llm_name"] == "fakeh/h-1"
            reply, activities = _stream_turn(ws, "hello harness")
            assert reply == "harness[m1]: hello harness"
            kinds = [a.get("activity_type") for a in activities]
            assert "assistant_reasoning" in kinds
            done = [a for a in activities if a.get("activity_type") == "tool_done"]
            assert done and done[0]["name"].startswith("web_search")

            # Switch within the bound backend: applied before the next turn.
            resp = client.post(f"{ext_base}/model", json={"model": "fakeh/h-2"})
            assert resp.status_code == 200
            assert resp.json() == {"status": "switched", "model": "fakeh/h-2"}
            reply, _ = _stream_turn(ws, "after switch")
            assert reply == "harness[m2]: after switch"

        # locked_creature: another backend's model is refused.
        resp = client.post(f"{ext_base}/model", json={"model": "openai/gpt-5.4-nano"})
        assert resp.status_code == 400
        assert "can only use models of backend 'fakeh'" in resp.json()["detail"]
        resp = client.get(f"/api/sessions/active/{ext_sid}")
        [ext_status] = resp.json()["creatures"]
        assert ext_status["llm_name"] == "fakeh/h-2"
        assert ext_status["locked_backend"] == "fakeh"
        assert ext_status["creature_class"].endswith(":E2EHarness")

        # History edits belong to the harness: regenerate answers unsupported.
        resp = client.post(f"{ext_base}/regenerate", json={})
        assert resp.status_code == 409
        assert "not supported by this creature" in resp.json()["detail"]

        user_turns = [
            m["content"]
            for m in _snapshot_messages(client, ext_sid, ext_cid)
            if m.get("role") == "user"
        ]
        assert user_turns == ["hello harness", "after switch"]
        events = client.get(f"{ext_base}/history").json()["events"]
        assert "tool_call" in {e.get("type") for e in events}
        resp = client.delete(f"/api/sessions/active/{ext_sid}")
        assert resp.status_code == 200

        # 10. "Server restart" — a SECOND app over the same session dir
        #     (the saved-index sidecar now pre-exists, like any real
        #     deployment after its first boot). A new named session must
        #     still reach the saved list after close; the old one stays.
        engine2 = Terrarium(session_dir=str(session_dir))
        service2 = LocalTerrariumService(engine2)
        set_service(service2)
        app2 = create_app()
        with TestClient(app2) as client2:
            resp = client2.get("/api/sessions")
            assert resp.status_code == 200
            assert any(
                s.get("filename", "").startswith(creature_id)
                for s in resp.json()["sessions"]
            ), "previous session lost after restart"

            resp = client2.post(
                "/api/sessions/active/agents",
                json={"config_path": str(creature_dir), "name": "still-water"},
            )
            assert resp.status_code == 200
            sid2 = resp.json()["session_id"]
            cid2 = resp.json()["agent_id"]
            with client2.websocket_connect(
                f"/ws/sessions/{sid2}/creatures/{cid2}/chat"
            ) as ws:
                ws.receive_json()  # session_info
                reply2, _ = _stream_turn(ws, "second app turn please")
                assert reply2 == _REPLY_SECOND_APP
            resp = client2.get(f"/api/sessions/{sid2}/creatures/still-water/history")
            assert resp.status_code == 200
            types2 = {e.get("type") for e in resp.json()["events"]}
            assert "text_chunk" in types2, sorted(types2)
            resp = client2.delete(f"/api/sessions/active/agents/{cid2}")
            assert resp.status_code == 200
            resp = client2.get("/api/sessions")
            filenames = [s.get("filename", "") for s in resp.json()["sessions"]]
            assert any(f.startswith(cid2) for f in filenames), (
                "session created AFTER the index sidecar existed never "
                f"reached the saved list: {filenames!r}"
            )
            assert any(f.startswith(creature_id) for f in filenames)

    def test_persistence_and_resume_journey(
        self, client: TestClient, creature_dir: Path, scripted_llm: ScriptedLLM
    ) -> None:
        """One whole UI session: create + run a turn → saved-session
        list → on-disk history index + per-target read → viewer turns
        + events → stop → resume → start → delete."""
        # Create + run a turn over the HTTP chat fallback so the
        # ``.kohakutr`` store fills (frontend: agentAPI.create then a
        # chat POST when the WS path is unavailable).
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        created = resp.json()
        session_id = created["session_id"]
        creature_id = created["agent_id"]

        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/chat",
            json={"message": "persist this turn"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"response": _REPLY_GREET}

        # Saved-session list (frontend: sessionAPI.list with refresh).
        resp = client.get("/api/sessions", params={"refresh": "true"})
        assert resp.status_code == 200
        listing = resp.json()
        assert listing["total"] == 1
        saved = listing["sessions"][0]
        saved_name = saved["name"]
        assert "alice" in saved["agents"]

        # Projects (frontend: History rail): found, renamed (saved), used as a
        # session-list filter and label, then forgotten back to found.
        assert saved["pwd"]
        found = client.get("/api/projects").json()["projects"]
        assert [
            (p["saved"], p["session_count"], p["running_count"]) for p in found
        ] == [(False, 1, 1)]
        project = found[0]
        assert saved["project"] == {"id": project["id"], "name": project["name"]}
        resp = client.patch(
            f"/api/projects/{project['id']}", json={"name": "Journey", "pinned": True}
        )
        assert resp.status_code == 200
        assert (resp.json()["saved"], resp.json()["name"]) == (True, "Journey")
        scoped = client.get("/api/sessions", params={"project": project["id"]}).json()
        assert [row["name"] for row in scoped["sessions"]] == [saved_name]
        assert scoped["sessions"][0]["project"]["name"] == "Journey"
        assert (
            client.get("/api/sessions", params={"project": "none"}).json()["total"] == 0
        )
        live_rows = [r for r in client.get("/api/sessions/open").json() if r["is_live"]]
        assert [r["project"]["name"] for r in live_rows] == ["Journey"]
        resp = client.delete(f"/api/projects/{project['id']}")
        assert resp.json() == {"status": "forgotten", "id": project["id"]}
        again = client.get("/api/projects").json()["projects"]
        assert [(p["id"], p["saved"]) for p in again] == [(project["id"], False)]

        assert session_id != saved_name
        resp = client.get(
            f"/api/sessions/{session_id}/memory/search",
            params={"q": "persist", "mode": "fts"},
        )
        assert resp.status_code == 200, resp.text
        assert any(
            "persist this turn" in result["content"]
            for result in resp.json()["results"]
        )

        # On-disk history index + per-target history read.
        resp = client.get(f"/api/sessions/{saved_name}/history")
        assert resp.status_code == 200
        assert "alice" in resp.json().get("targets", [])

        resp = client.get(f"/api/sessions/{saved_name}/history/alice")
        assert resp.status_code == 200
        disk_blob = str(resp.json())
        assert "persist this turn" in disk_blob
        assert _REPLY_GREET in disk_blob

        # Viewer turns endpoint (frontend: sessionAPI.getTurns) — the
        # one turn we ran shows up as a rollup row for turn 1.
        resp = client.get(
            f"/api/sessions/{saved_name}/turns", params={"agent": "alice"}
        )
        assert resp.status_code == 200
        turns = resp.json()
        assert turns["total"] == 1
        assert turns["turns"][0]["turn_index"] == 1

        # Viewer events endpoint (frontend: sessionAPI.getEvents) — the
        # recorded event log carries the user_input for turn 1.
        resp = client.get(
            f"/api/sessions/{saved_name}/events", params={"agent": "alice"}
        )
        assert resp.status_code == 200
        ev_payload = resp.json()
        ev_types = {e.get("type") for e in ev_payload["events"]}
        assert "user_input" in ev_types
        assert all(e.get("turn_index") == 1 for e in ev_payload["events"])

        # Inline UI: a reply with a <ui> block; one client moves its slider,
        # the other client sees it, a bad block is refused, and the state
        # is in the history the frontend loads.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/chat",
            json={"message": "inline ui turn"},
        )
        assert resp.json() == {"response": _REPLY_INLINE}
        inline_turn = next(
            e
            for e in client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history"
            ).json()["events"]
            if e.get("type") == "assistant_message"
            and _INLINE_BLOCK in str(e.get("message", {}).get("content"))
        )
        ((block, _),) = block_ids(_INLINE_BLOCK)
        address = {
            "ui_turn": inline_turn["turn_index"],
            "ui_branch": inline_turn["branch_id"],
            "block": block,
        }
        ws_url = f"/ws/sessions/{session_id}/creatures/{creature_id}/chat"
        with (
            client.websocket_connect(ws_url) as ws_a,
            client.websocket_connect(ws_url) as ws_b,
        ):
            assert ws_a.receive_json()["activity_type"] == "session_info"
            assert ws_b.receive_json()["activity_type"] == "session_info"
            ws_a.send_json(
                {"type": "inline_ui_state", **address, "state": {"tip": 18, "x": 1}}
            )
            seen = _receive_until(ws_b, "inline_ui_state")
            assert {k: seen[k] for k in (*address, "state")} == {
                **address,
                "state": {"tip": 18},
            }
            ws_a.send_json(
                {
                    "type": "inline_ui_state",
                    **address,
                    "block": "deadbeef.0",
                    "state": {"tip": 1},
                }
            )
            ack = _receive_until(ws_a, "widget_ack")
            assert (ack["kind"], ack["status"]) == ("inline_ui_state", "unknown")
        recorded = [
            e
            for e in client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history"
            ).json()["events"]
            if e.get("type") == "inline_ui_state"
        ]
        assert [(e["block"], e["state"]) for e in recorded] == [(block, {"tip": 18})]

        # Stop the live session first — on Windows the SQLite handle
        # must be released before resume re-opens the same file.
        resp = client.delete(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert client.get("/api/sessions/active").json() == []

        # Another writer (for example a CLI) holds the session file: resume
        # answers 409 Conflict, leaves no half-started session, and works
        # again once the other writer lets go.
        saved_path = Path(os.environ["KT_SESSION_DIR"]) / saved["filename"]
        with closing(SessionStore(saved_path, writer_lock=True)):
            resp = client.post(f"/api/sessions/{saved_name}/resume")
            assert resp.status_code == 409, resp.text
            assert (
                f"Session is open in this process (pid {os.getpid()}):"
                in resp.json()["detail"]
            )
            assert client.get("/api/sessions/active").json() == []

        # Resume from disk (frontend: sessionAPI.resume).
        resp = client.post(f"/api/sessions/{saved_name}/resume")
        assert resp.status_code == 200
        resumed = resp.json()
        assert resumed["type"] == "agent"
        assert resumed["session_name"] == "alice"
        resumed_id = resumed["instance_id"]
        resumed_creature_id = resumed["session"]["creatures"][0]["creature_id"]
        resp = client.get(f"/api/sessions/active/{resumed_id}")
        assert resp.status_code == 200
        assert resp.json()["creatures"][0]["running"] is False

        resp = client.get(
            f"/api/sessions/{resumed_id}/memory/search",
            params={"q": "persist", "mode": "fts"},
        )
        assert resp.status_code == 200, resp.text
        assert any(
            "persist this turn" in result["content"]
            for result in resp.json()["results"]
        )

        # The restored session is registered in the active list, and its
        # conversation still carries the original turn.
        resp = client.get("/api/sessions/active")
        assert resp.status_code == 200
        assert [s["session_id"] for s in resp.json()] == [resumed_id]

        resp = client.get(f"/api/sessions/{resumed_id}/creatures/alice/history")
        assert resp.status_code == 200
        resumed_history = resp.json()
        resumed_blob = str(_snapshot_messages(client, resumed_id, "alice"))
        assert "persist this turn" in resumed_blob
        assert _REPLY_GREET in resumed_blob
        # The inline block's state comes back with the resumed history.
        assert [
            (e["ui_turn"], e["block"], e["state"])
            for e in resumed_history["events"]
            if e.get("type") == "inline_ui_state"
        ] == [(address["ui_turn"], block, {"tip": 18})]
        # The restored turn/branch counters carried over: the recorded
        # run had exactly one turn on branch 1.
        turn1_branches = {
            e.get("branch_id")
            for e in resumed_history["events"]
            if e.get("turn_index") == 1 and e.get("branch_id") is not None
        }
        assert turn1_branches == {1}

        resp = client.post(f"/api/sessions/{resumed_id}/creatures/alice/start")
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "started",
            "creature_id": resumed_creature_id,
        }
        resp = client.get(f"/api/sessions/active/{resumed_id}")
        assert resp.status_code == 200
        assert resp.json()["creatures"][0]["running"] is True

        # The started creature accepts a fresh chat turn.
        resp = client.post(
            f"/api/sessions/{resumed_id}/creatures/alice/chat",
            json={"message": "post-resume turn"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"response": _REPLY_GREET}

        # Regenerate the resumed creature's first turn — opens a second
        # branch on turn 1, recorded in the event log.
        resp = client.post(
            f"/api/sessions/{resumed_id}/creatures/alice/regenerate",
            json={"turn_index": 1},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"
        resp = client.get(f"/api/sessions/{resumed_id}/creatures/alice/history")
        assert resp.status_code == 200
        turn1_branches_after = {
            e.get("branch_id")
            for e in resp.json()["events"]
            if e.get("turn_index") == 1 and e.get("branch_id") is not None
        }
        assert turn1_branches_after == {1, 2}

        # Stop it, then DELETE the saved file off disk.
        resp = client.delete(f"/api/sessions/active/{resumed_id}")
        assert resp.status_code == 200

        resp = client.delete(f"/api/sessions/{saved_name}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"

        resp = client.get("/api/sessions", params={"refresh": "true"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 0
