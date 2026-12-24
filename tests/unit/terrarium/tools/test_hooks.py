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

    def test_hook_exception_returns_empty_list(self):
        def hook(workspace):
            raise RuntimeError("catalog scan failed")

        group_hooks.register_spawnable(hook)
        assert group_hooks.list_spawnable(object()) == []


# ── resolve_workspace ───────────────────────────────────────


class TestResolveWorkspace:

    def test_hook_exception_returns_none(self):
        def hook(engine, creature):
            raise KeyError("no workspace")

        group_hooks.register_workspace_resolver(hook)
        assert group_hooks.resolve_workspace(object(), _Creature()) is None


# ── outside_names / write_outside ───────────────────────────


class TestOutside:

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
