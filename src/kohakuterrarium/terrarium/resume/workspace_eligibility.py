"""Workspace-move eligibility computed from loaded session state."""

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.bootstrap.llm import config_names_llm
from kohakuterrarium.external.binding import kind_of, saved_picks
from kohakuterrarium.external.harness import HARNESS_STATE_SUFFIX
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    parse_manifest,
    unpack_creature_config,
)
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.switches import SANDBOX_UNLOCK

sandbox = deferred_module("kohakuterrarium.builtins.plugins.sandbox.plugin")


def saved_reason(meta, state) -> str | None:
    if len(meta.get("cluster_members") or ()) > 1:
        return "mixed_node_unsupported"
    if (meta.get("workspace_resume_state") or {}).get("status") == "partial_dirty":
        return "workspace_unavailable"
    try:
        raw = meta.get(MANIFEST_KEY)
        agents = meta.get("agents") or ["agent"]
        if any(
            state.get(f"{name}:{HARNESS_STATE_SUFFIX}") is not None for name in agents
        ):
            return "external_creature_unsupported"
        if raw is not None:
            manifest = parse_manifest(raw)
            if len({c.pwd for c in manifest.creatures}) > 1:
                return "mixed_workspace_unsupported"
            configs = [(c.name, unpack_creature_config(c)) for c in manifest.creatures]
        elif meta.get("config_type") == "terrarium":
            return "workspace_unavailable"
        elif snapshot := meta.get("config_snapshot"):
            configs = [(agents[0], unpack_agent_config(snapshot))]
        elif ref := meta.get("config_path"):
            configs = [(agents[0], load_agent_config(ref))]
        else:
            return "workspace_unavailable"
        for name, cfg in configs:
            if state.get(f"{name}:{HARNESS_STATE_SUFFIX}") is not None:
                return "external_creature_unsupported"
            # One that only follows the default model has no conversation elsewhere.
            pick = next(iter(saved_picks(cfg, state, name)), None)
            if (pick or config_names_llm(cfg)) and kind_of(cfg, pick):
                return "external_creature_unsupported"
            for plugin in cfg.plugins:
                opts = plugin.get("options") or {}
                if (
                    plugin.get("name") == "sandbox"
                    and plugin.get("enabled", True)
                    and opts.get("enabled", True)
                    and str(opts.get("backend", "auto")).lower() != "off"
                    and opts.get("locked")
                    and not SANDBOX_UNLOCK.read(False)
                ):
                    return "sandbox_pinned"
    except Exception:
        return "workspace_unavailable"
    return None
