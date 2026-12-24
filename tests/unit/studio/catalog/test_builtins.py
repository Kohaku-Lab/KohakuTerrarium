"""Unit tests for :mod:`kohakuterrarium.studio.catalog.builtins`."""

from kohakuterrarium.studio.catalog import builtins as builtins_mod

# ── list_builtin_tool_entries ───────────────────────────────


class TestListBuiltinToolEntries:
    def test_includes_known_builtin_tools_with_full_shape(self):
        out = builtins_mod.list_builtin_tool_entries()
        by_name = {e["name"]: e for e in out}
        # bash is a known builtin tool; it must surface with the full
        # catalog entry shape.
        assert "bash" in by_name
        bash = by_name["bash"]
        assert bash["source"] == "builtin"
        assert bash["type"] == "builtin"
        assert bash["execution_mode"] == "direct"
        assert isinstance(bash["needs_context"], bool)
        assert isinstance(bash["has_doc"], bool)
        # Every entry has a non-empty name + a description string.
        assert all(e["name"] and isinstance(e["description"], str) for e in out)


# ── list_builtin_subagent_entries ───────────────────────────


class TestListBuiltinSubagentEntries:
    def test_includes_known_subagents_with_full_shape(self):
        out = builtins_mod.list_builtin_subagent_entries()
        by_name = {e["name"]: e for e in out}
        # The builtin sub-agent catalog ships explore/plan/research/etc.
        assert by_name, "expected at least one builtin sub-agent"
        sample = next(iter(by_name.values()))
        assert sample["source"] == "builtin"
        assert isinstance(sample["tools"], list)
        assert isinstance(sample["can_modify"], bool)


# ── list_universal_trigger_entries ──────────────────────────


class TestListUniversalTriggerEntries:
    def test_only_universal_triggers_with_full_shape(self):
        out = builtins_mod.list_universal_trigger_entries()
        # Every entry is sourced from a universal trigger class.
        for e in out:
            assert e["source"] == "builtin"
            assert e["type"] == "trigger"
            assert e["name"]
            assert isinstance(e["param_schema"], dict)


# ── extension_module_types ──────────────────────────────────


class TestListBuiltinDriveRegistrationEntries:

    def test_pinned_to_authoritative_descriptor(self):
        # The hardcoded builtin catalog entries (kept terrarium-free for the CLI)
        # must not drift from the authoritative ``*.descriptor()``.
        from kohakuterrarium.terrarium.drive.goal import GoalDriveRegistration
        from kohakuterrarium.terrarium.drive.registration.registration import (
            GenericDriveRegistration,
        )

        by_name = {
            e["name"]: e for e in builtins_mod.list_builtin_drive_registration_entries()
        }
        for reg in (GenericDriveRegistration(), GoalDriveRegistration()):
            d = reg.descriptor()
            entry = by_name[d.name]
            assert entry["name"] == d.name
            assert entry["kind"] == d.kind
            assert entry["schema_version"] == d.schema_version
            assert entry["description"] == d.description


# ── list_builtins ────────────────────────────────────────────


class TestListBuiltins:

    def test_drive_registration_kind_dispatches(self):
        assert (
            builtins_mod.list_builtins("drive_registrations")
            == builtins_mod.list_builtin_drive_registration_entries()
        )
        assert builtins_mod.list_builtins(
            "drive-registration"
        ) == builtins_mod.list_builtins("drive_registrations")


# ── exception path in tool entry ─────────────────────────────


class TestToolEntryFallback:
    def test_execution_mode_failure_falls_back(self, monkeypatch):
        """When tool.execution_mode raises, falls back to 'direct'."""

        class _BadTool:
            description = "x"
            needs_context = False
            require_manual_read = False

            @property
            def execution_mode(self):
                raise RuntimeError("bad")

        monkeypatch.setattr(builtins_mod, "list_builtin_tools", lambda: ["bad"])
        monkeypatch.setattr(builtins_mod, "get_builtin_tool", lambda n: _BadTool())
        out = builtins_mod.list_builtin_tool_entries()
        assert out[0]["execution_mode"] == "direct"
