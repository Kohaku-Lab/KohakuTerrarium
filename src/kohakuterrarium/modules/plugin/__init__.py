"""Export plugin lifecycle, context, management, and option validation APIs."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "BackgroundModel": "kohakuterrarium.llm.profiles.background",
    "ModelIdentity": "kohakuterrarium.llm.profiles.types",
    "BasePlugin": "kohakuterrarium.modules.plugin.base",
    "PluginBlockError": "kohakuterrarium.modules.plugin.base",
    "PluginContext": "kohakuterrarium.modules.plugin.base",
    "CallEnd": "kohakuterrarium.modules.plugin.calls",
    "StopTurn": "kohakuterrarium.modules.plugin.calls",
    "CreatureInfo": "kohakuterrarium.modules.plugin.creature",
    "DriveInfo": "kohakuterrarium.modules.plugin.creature",
    "MemoryNote": "kohakuterrarium.modules.plugin.creature",
    "SessionInfo": "kohakuterrarium.modules.plugin.creature",
    "PluginManager": "kohakuterrarium.modules.plugin.manager.manager",
    "PluginOptionError": "kohakuterrarium.modules.plugin.option_validation",
    "validate_plugin_options": "kohakuterrarium.modules.plugin.option_validation",
    "ConversationRecord": "kohakuterrarium.session.history.conversation_log",
    "PearlRef": "kohakuterrarium.session.pearls.made",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
