"""Defensive-path coverage for the api/ws/* endpoints.

Every WS endpoint wraps its error-frame ``send_json`` in a nested
``except Exception: pass`` so a socket that's already gone during the
error-handling itself doesn't re-raise out of the endpoint. These
tests drive a fake WebSocket whose ``send_json`` / ``close`` raise so
those nested handlers actually execute — the documented contract is
"never propagate out of the endpoint", which we assert by the call
returning normally.
"""

from kohakuterrarium.api.ws import io as io_mod
from kohakuterrarium.api.ws import logs as logs_mod
from kohakuterrarium.api.ws import observer as observer_mod


class _FlakyWebSocket:
    """Fake WebSocket whose send/close can be made to raise.

    ``send_fail_after`` — the Nth send_json (0-indexed) and every send
    after it raises. ``close_fails`` — every ``close()`` raises.
    """

    def __init__(self, *, send_fail_after=None, close_fails=False):
        self.accepted = False
        self.closed = False
        self.sent: list[dict] = []
        self._send_fail_after = send_fail_after
        self._close_fails = close_fails
        self._send_count = 0

    async def accept(self):
        self.accepted = True

    async def send_json(self, payload):
        idx = self._send_count
        self._send_count += 1
        if self._send_fail_after is not None and idx >= self._send_fail_after:
            raise RuntimeError("socket gone")
        self.sent.append(payload)

    async def close(self, code=None):
        if self._close_fails:
            raise RuntimeError("close failed")
        self.closed = True


# ── io WS — nested send failures ───────────────────────────────


class TestIoWsDefensive:
    async def test_keyerror_branch_send_failure_swallowed(self, monkeypatch):
        # attach_io raises KeyError; the error-frame send itself fails →
        # the nested handler swallows it and the endpoint still returns.
        async def _attach(ws, service, sid, cid):
            raise KeyError("not found")

        monkeypatch.setattr(io_mod, "attach_io", _attach)
        ws = _FlakyWebSocket(send_fail_after=0)
        # Must not raise.
        await io_mod.session_creature_chat(ws, "g", "alice", service=object())
        assert ws.closed is True

    async def test_generic_branch_send_failure_swallowed(self, monkeypatch):
        async def _attach(ws, service, sid, cid):
            raise RuntimeError("io broken")

        monkeypatch.setattr(io_mod, "attach_io", _attach)
        ws = _FlakyWebSocket(send_fail_after=0)
        await io_mod.session_creature_chat(ws, "g", "alice", service=object())
        assert ws.closed is True


# ── logs WS — nested send + close failures ─────────────────────


class TestLogsWsDefensive:
    async def test_error_frame_send_failure_swallowed(self, monkeypatch, tmp_path):
        log = tmp_path / "log.txt"
        log.write_text("x")
        monkeypatch.setattr(logs_mod, "_find_current_process_log", lambda: log)

        async def _boom(path, ws):
            raise RuntimeError("tail crashed")

        monkeypatch.setattr(logs_mod, "_tail_file", _boom)
        # The meta frame (index 0) goes out; the error frame (index 1)
        # fails — nested handler swallows it.
        ws = _FlakyWebSocket(send_fail_after=1)
        await logs_mod.tail_logs(ws)
        # meta frame still made it out.
        assert ws.sent and ws.sent[0]["type"] == "meta"

    async def test_close_failure_swallowed(self, monkeypatch, tmp_path):
        log = tmp_path / "log.txt"
        log.write_text("x")
        monkeypatch.setattr(logs_mod, "_find_current_process_log", lambda: log)

        async def _boom(path, ws):
            raise RuntimeError("tail crashed")

        monkeypatch.setattr(logs_mod, "_tail_file", _boom)
        # The error frame sends fine, but close() raises → the inner
        # close-failure handler logs and swallows.
        ws = _FlakyWebSocket(close_fails=True)
        await logs_mod.tail_logs(ws)
        types = [s["type"] for s in ws.sent]
        assert "error" in types


# ── observer WS — nested send failure ──────────────────────────


class TestObserverWsDefensive:
    async def test_not_found_send_failure_swallowed(self):
        class _Svc:
            async def get_graph(self, sid):
                return None

        ws = _FlakyWebSocket(send_fail_after=0)
        # send of the not-found error frame fails → swallowed; close runs.
        await observer_mod.session_channel_observer(ws, "ghost", _Svc())
        assert ws.closed is True
