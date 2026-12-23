"""Unit tests for :mod:`kohakuterrarium.terrarium.tools.hooks`.

The module is a registration/dispatch shim: studio-tier behaviour is
plugged in at import time, and when nothing is registered every call
degrades gracefully.  Each test restores module globals afterwards so
the tests are order-independent.
"""

import pytest

from kohakuterrarium.terrarium.tools import hooks as group_hooks


@pytest.fixture(autouse=True)
def _reset_hooks():
    """Snapshot + restore the module-level hook globals."""
    saved = (
        group_hooks._store_attach,
        group_hooks._name_apply,
        group_hooks._spawnable,
        group_hooks._workspace_resolver,
        group_hooks._outside_names,
        group_hooks._outside_deliver,
    )
    group_hooks._store_attach = None
    group_hooks._name_apply = None
    group_hooks._spawnable = None
    group_hooks._workspace_resolver = None
    group_hooks._outside_names = group_hooks._outside_deliver = None
    yield
    (
        group_hooks._store_attach,
        group_hooks._name_apply,
        group_hooks._spawnable,
        group_hooks._workspace_resolver,
        group_hooks._outside_names,
        group_hooks._outside_deliver,
    ) = saved


class _Creature:
    def __init__(self):
        self.name = None


# ── attach_session_store ────────────────────────────────────


class TestAttachSessionStore:
    async def test_noop_when_unregistered(self):
        # No hook → silently returns, nothing raised.
        await group_hooks.attach_session_store(object(), _Creature())

    async def test_dispatches_with_kwargs(self):
        calls = []

        def hook(engine, creature, *, config_path="", config_type="agent"):
            calls.append((engine, creature, config_path, config_type))

        group_hooks.register_store_attach(hook)
        eng, cr = object(), _Creature()
        await group_hooks.attach_session_store(
            eng, cr, config_path="/x/agent.yaml", config_type="agent"
        )
        assert calls == [(eng, cr, "/x/agent.yaml", "agent")]

    async def test_defaults_passed_through(self):
        seen = {}

        def hook(engine, creature, *, config_path="", config_type="agent"):
            seen["config_path"] = config_path
            seen["config_type"] = config_type

        group_hooks.register_store_attach(hook)
        await group_hooks.attach_session_store(object(), _Creature())
        assert seen == {"config_path": "", "config_type": "agent"}

    async def test_async_attach_completes_before_returning(self):
        attached = []

        async def hook(engine, creature, **kwargs):
            attached.append(creature)

        creature = _Creature()
        group_hooks.register_store_attach(hook)
        await group_hooks.attach_session_store(object(), creature)
        assert attached == [creature]

    async def test_hook_exception_is_swallowed(self):
        def hook(engine, creature, *, config_path="", config_type="agent"):
            raise RuntimeError("store attach blew up")

        group_hooks.register_store_attach(hook)
        # Must not propagate.
        await group_hooks.attach_session_store(object(), _Creature())


# ── apply_creature_name ─────────────────────────────────────


class TestApplyCreatureName:
    def test_fallback_sets_name_directly(self):
        cr = _Creature()
        group_hooks.apply_creature_name(cr, "alice")
        assert cr.name == "alice"

    def test_registered_hook_used(self):
        calls = []

        def hook(creature, name):
            calls.append((creature, name))
            creature.name = f"hooked:{name}"

        group_hooks.register_name_apply(hook)
        cr = _Creature()
        group_hooks.apply_creature_name(cr, "bob")
        assert calls == [(cr, "bob")]
        assert cr.name == "hooked:bob"

    def test_hook_exception_falls_back_to_direct_assignment(self):
        def hook(creature, name):
            raise ValueError("bad name apply")

        group_hooks.register_name_apply(hook)
        cr = _Creature()
        group_hooks.apply_creature_name(cr, "carol")
        # Fell back to the plain assignment.
        assert cr.name == "carol"


# ── list_spawnable ──────────────────────────────────────────


class TestListSpawnable:
    def test_empty_when_unregistered(self):
        assert group_hooks.list_spawnable(None) == []
        assert group_hooks.list_spawnable(object()) == []

    def test_registered_hook_returns_catalog(self):
        ws = object()

        def hook(workspace):
            assert workspace is ws
            return [{"name": "explorer"}, {"name": "writer"}]

        group_hooks.register_spawnable(hook)
        out = group_hooks.list_spawnable(ws)
        assert out == [{"name": "explorer"}, {"name": "writer"}]

    def test_hook_exception_returns_empty_list(self):
        def hook(workspace):
            raise RuntimeError("catalog scan failed")

        group_hooks.register_spawnable(hook)
        assert group_hooks.list_spawnable(object()) == []


# ── resolve_workspace ───────────────────────────────────────


class TestResolveWorkspace:
    def test_none_when_unregistered(self):
        assert group_hooks.resolve_workspace(object(), _Creature()) is None

    def test_registered_hook_returns_handle(self):
        sentinel = object()

        def hook(engine, creature):
            return sentinel

        group_hooks.register_workspace_resolver(hook)
        assert group_hooks.resolve_workspace(object(), _Creature()) is sentinel

    def test_hook_exception_returns_none(self):
        def hook(engine, creature):
            raise KeyError("no workspace")

        group_hooks.register_workspace_resolver(hook)
        assert group_hooks.resolve_workspace(object(), _Creature()) is None

    def test_hook_returning_none_is_passed_through(self):
        def hook(engine, creature):
            return None

        group_hooks.register_workspace_resolver(hook)
        assert group_hooks.resolve_workspace(object(), _Creature()) is None


# ── register_* setters ──────────────────────────────────────


class TestRegisterSetters:
    def test_each_setter_assigns_its_global(self):
        a, b, c, d = (lambda *x, **k: None for _ in range(4))
        group_hooks.register_store_attach(a)
        group_hooks.register_name_apply(b)
        group_hooks.register_spawnable(c)
        group_hooks.register_workspace_resolver(d)
        assert group_hooks._store_attach is a
        assert group_hooks._name_apply is b
        assert group_hooks._spawnable is c
        assert group_hooks._workspace_resolver is d


# ── outside_names / write_outside ───────────────────────────


class TestOutside:
    def test_nobody_when_unregistered(self):
        assert group_hooks.outside_names(object()) == []
        assert group_hooks.write_outside(object(), None, "Ruby", "hi") is False

    def test_dispatches(self):
        engine, got = object(), []

        def deliver(*args):
            got.append(args)
            return args[2] == "Ruby"

        group_hooks.register_outside(lambda _engine: ["Ruby"], deliver)
        assert group_hooks.outside_names(engine) == ["Ruby"]
        assert group_hooks.write_outside(engine, "me", "Ruby", "hi")
        assert not group_hooks.write_outside(engine, "me", "Opal", "hi")
        assert got[0] == (engine, "me", "Ruby", "hi")

    def test_a_broken_list_names_nobody(self):
        def broken(_engine):
            raise RuntimeError("no list")

        group_hooks.register_outside(broken, lambda *_: False)
        assert group_hooks.outside_names(object()) == []
