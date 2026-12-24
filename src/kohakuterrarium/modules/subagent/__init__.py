"""Export sub-agent configuration and runtime APIs."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "SubAgent": "kohakuterrarium.modules.subagent.base",
    "SubAgentJob": "kohakuterrarium.modules.subagent.manager",
    "SubAgentResult": "kohakuterrarium.modules.subagent.result",
    "ContextUpdateMode": "kohakuterrarium.modules.subagent.config",
    "OutputTarget": "kohakuterrarium.modules.subagent.config",
    "SubAgentConfig": "kohakuterrarium.modules.subagent.config",
    "SubAgentInfo": "kohakuterrarium.modules.subagent.config",
    "SubAgentManager": "kohakuterrarium.modules.subagent.manager",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
