"""``todo``: a to-do list the model keeps, repeated near the latest message.

The plugin contributes the ``todo`` tool and attaches a short copy of the list
to outgoing requests as the conversation grows. The stored conversation never
contains a copy. It is off by default.
"""

from typing import Any

from kohakuterrarium.builtins.plugins.todo.board import ListHistory
from kohakuterrarium.builtins.plugins.todo.reminders import ReminderTrail
from kohakuterrarium.builtins.tools.todo import (
    BOARD_SERVICE,
    MAX_ITEMS,
    UNCHANGED,
    Item,
    TodoTool,
)
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
)
from kohakuterrarium.modules.plugin.option_validation import validate_plugin_options
from kohakuterrarium.modules.tool.base import BaseTool

DEFAULT_INTERVAL_TOKENS = 4000
MAX_INTERVAL_TOKENS = 1_000_000
DEFAULT_MAX_ITEMS_SHOWN = 20


class TodoPlugin(BasePlugin):
    """Keeps one to-do list per creature and reminds the model of it."""

    name = "todo"
    description = (
        "To-do list: the agent keeps a list that is repeated near the latest message."
    )
    priority = 2  # Runs before later pre_llm_call hooks that may rewrite messages.

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "interval_tokens": {
                "type": "int",
                "default": DEFAULT_INTERVAL_TOKENS,
                "min": 0,
                "max": MAX_INTERVAL_TOKENS,
                "doc": (
                    "Repeat the list once about this many tokens have passed since "
                    "it last appeared. 0 repeats it on every new message."
                ),
            },
            "max_items_shown": {
                "type": "int",
                "default": DEFAULT_MAX_ITEMS_SHOWN,
                "min": 1,
                "max": MAX_ITEMS,
                "doc": (
                    "Most items one reminder shows, unfinished ones first; the "
                    "reminder says how many it leaves out."
                ),
            },
        }

    def __init__(
        self,
        *,
        interval_tokens: Any = None,
        max_items_shown: Any = None,
        options: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()
        opts: dict[str, Any] = dict(options or {})
        if interval_tokens is not None:
            opts.setdefault("interval_tokens", interval_tokens)
        if max_items_shown is not None:
            opts.setdefault("max_items_shown", max_items_shown)
        self.options = validate_plugin_options(self.name, opts, self.option_schema())
        self.refresh_options()
        self.tool = TodoTool()
        self._lists = ListHistory()
        self._trail = ReminderTrail()
        self._just_listed = False

    def refresh_options(self) -> None:
        """Fill in the default of every option that is unset."""
        for key, spec in self.option_schema().items():
            if self.options.get(key) is None:
                self.options[key] = spec["default"]

    def contribute_tools(self) -> list[BaseTool]:
        return [self.tool]

    async def on_load(self, context: PluginContext) -> None:
        self._lists.bind(context)

    def on_disable(self) -> None:
        self._trail.clear()
        self._just_listed = False

    def current_items(self) -> list[Item]:
        """The list of the live conversation branch."""
        return self._lists.current()

    def replace_items(self, items: list[Item]) -> None:
        """Save a new list for the live conversation branch."""
        self._lists.replace(items)

    def note_listed(self) -> None:
        """Count the coming tool result as an appearance of the list."""
        self._just_listed = True

    async def pre_tool_dispatch(self, call: Any, context: PluginContext) -> None:
        """Refuse background promotion for this creature's ``todo`` calls."""
        registry = context.registry
        tool = registry.get_tool(call.name) if registry is not None else None
        if isinstance(tool, TodoTool) and call.args.get("run_in_background"):
            raise PluginBlockError(
                "The todo tool runs immediately and does not support "
                f"run_in_background. {UNCHANGED}"
            )
        return None

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> None:
        """Hand the list to this creature's own ``todo`` calls.

        A sub-agent runs its own plugins on the tools it shares with its
        parent, so its calls arrive at the tool without a list.
        """
        context = kwargs.get("context")
        if isinstance(kwargs.get("tool"), TodoTool) and context is not None:
            context.runtime_services[BOARD_SERVICE] = self

    async def pre_llm_call(
        self, messages: list[dict], **kwargs: Any
    ) -> list[dict] | None:
        just_listed, self._just_listed = self._just_listed, False
        items, source = self._lists.current_with_source()
        return self._trail.apply(
            messages,
            items,
            interval_tokens=self.options["interval_tokens"],
            max_items=self.options["max_items_shown"],
            just_listed=just_listed,
            source=source,
            path=self._lists.live_path(),
        )
