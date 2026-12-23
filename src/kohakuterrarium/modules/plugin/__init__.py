"""Export plugin lifecycle, context, management, and option validation APIs."""

from kohakuterrarium.llm.profiles.background import BackgroundModel
from kohakuterrarium.llm.profiles.types import ModelIdentity
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
)
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.modules.plugin.creature import CreatureInfo
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.plugin.option_validation import (
    PluginOptionError,
    validate_plugin_options,
)
from kohakuterrarium.session.history.conversation_log import ConversationRecord

__all__ = [
    "BackgroundModel",
    "BasePlugin",
    "CallEnd",
    "ConversationRecord",
    "CreatureInfo",
    "ModelIdentity",
    "PluginBlockError",
    "PluginContext",
    "PluginManager",
    "PluginOptionError",
    "StopTurn",
    "validate_plugin_options",
]
