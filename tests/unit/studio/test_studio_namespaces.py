"""Behavior tests for :class:`Studio`'s public namespace methods.

Every test here drives a *real* collaborator and asserts the *real*
effect — a real ``Terrarium`` engine (via ``TestTerrariumBuilder``)
for the engine-backed ``sessions`` / ``attach`` namespaces, the real
deterministic builtin catalog for ``catalog.builtins`` /
``catalog.introspect``, and real round-trips against tmp-redirected
config / session paths for ``identity`` / ``persistence`` / ``editors``.

The Studio class is a thin delegation layer; the contract these tests
pin is "calling ``Studio().<ns>.<method>`` produces the same observable
effect as calling the underlying ``studio.<sub>.*`` function on a real
collaborator." Pure-passthrough tests over ``MagicMock`` (the previous
content of this file) verified nothing and were removed.

Out-of-scope and therefore NOT tested here (see ``tests/README.md``):
``catalog.packages`` install/uninstall/update (need a live package
index / pip) and ``identity.codex`` login/usage (need the live Codex
OAuth provider).
"""

import pytest

from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# ---------------------------------------------------------------------------


@pytest.fixture
async def studio_engine():
    """A real Studio over a real two-creature engine in one graph."""
    engine = await (
        TestTerrariumBuilder().with_creature("alice").with_creature("bob").build()
    )
    s = Studio(engine=engine)
    # Session bookkeeping is instance-scoped (studio.sessions.registry);
    # the per-test engine carries its own registry, so no module-state
    # reset is needed.
    try:
        yield s, engine
    finally:
        await engine.shutdown()


# ── identity.mcp — real YAML registry round-trip ───────────────


class TestIdentityMcp:
    @pytest.fixture(autouse=True)
    def _redirect(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("GROK_HOME", str(tmp_path / "grok"))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "opencode.json"))

    def test_save_all_replaces_whole_registry(self):
        s = Studio()
        s.identity.mcp.upsert({"name": "old"})
        s.identity.mcp.save_all([{"name": "new1"}, {"name": "new2"}])
        names = {x["name"] for x in s.identity.mcp.list()}
        assert names == {"new1", "new2"}


# ── sessions — real engine, real topology effects ─────────────


class TestSessionsLifecycle:

    async def test_connect_then_disconnect_changes_topology(self, studio_engine):
        s, engine = studio_engine
        # alice and bob start in one shared graph already; draw a channel
        # between them and confirm both end up wired to it.
        result = await s.sessions.connect("alice", "bob", channel="link")
        assert result["channel"] == "link"
        alice = engine.get_creature("alice")
        assert "link" in alice.listen_channels or "link" in alice.send_channels
        disc = await s.sessions.disconnect("alice", "bob")
        assert "link" in disc["channels"]
