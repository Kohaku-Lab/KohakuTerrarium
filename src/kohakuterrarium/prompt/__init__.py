"""Load, render, and compose system prompts."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "aggregate_system_prompt": "kohakuterrarium.prompt.aggregator",
    "build_context_message": "kohakuterrarium.prompt.aggregator",
    "load_prompt": "kohakuterrarium.prompt.loader",
    "load_prompt_with_fallback": "kohakuterrarium.prompt.loader",
    "load_prompts_folder": "kohakuterrarium.prompt.loader",
    "PromptTemplate": "kohakuterrarium.prompt.template",
    "render_template": "kohakuterrarium.prompt.template",
    "render_template_safe": "kohakuterrarium.prompt.template",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
