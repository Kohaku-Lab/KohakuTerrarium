"""Callable-trigger adapter.

Universal triggers become direct tools whose calls install long-lived runtime state.
"""

from typing import Any

from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class CallableTriggerTool(BaseTool):
    """Adapter exposing a setup-able trigger class as a callable tool."""

    works = "here"
    needs_context = True

    def __init__(self, trigger_cls: type[BaseTrigger]):
        if not getattr(trigger_cls, "universal", False):
            raise ValueError(
                f"{trigger_cls.__name__} is not universal "
                f"(set `universal = True` on the class to expose as a tool)."
            )
        if not getattr(trigger_cls, "setup_tool_name", ""):
            raise ValueError(
                f"{trigger_cls.__name__} is universal but did not declare "
                "`setup_tool_name`."
            )
        super().__init__()
        self._cls = trigger_cls

    @property
    def tool_name(self) -> str:
        return self._cls.setup_tool_name

    @property
    def description(self) -> str:
        base = self._cls.setup_description or self._cls.__doc__ or ""
        return base.strip()

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    @property
    def require_manual_read(self) -> bool:  # type: ignore[override]
        return bool(self._cls.setup_require_manual_read)

    @require_manual_read.setter
    def require_manual_read(self, _value: bool) -> None:
        # Class metadata remains authoritative despite BaseTool initialization.
        return None

    # Stable names let callers stop or resume the same trigger predictably.
    _NAME_ARG_SCHEMA: Any = {
        "type": "string",
        "description": (
            "A name of its own to remove it by; left out, the answer names one"
        ),
    }

    def get_parameters_schema(self) -> dict[str, Any]:
        base = self._cls.setup_param_schema or {"type": "object", "properties": {}}
        schema = {
            "type": base.get("type", "object"),
            "properties": {
                "name": self._NAME_ARG_SCHEMA,
                **base.get("properties", {}),
            },
        }
        if "required" in base:
            schema["required"] = list(base["required"])
        return schema

    def get_full_documentation(self, tool_format: str = "native") -> str:
        doc = self._cls.setup_full_doc.strip() or self._cls.setup_description.strip()
        schema = self._cls.setup_param_schema or {}
        props = schema.get("properties", {}) if isinstance(schema, dict) else {}
        required = set(schema.get("required", []) if isinstance(schema, dict) else [])
        lines = [f"# {self.tool_name}", "", doc, ""]
        if props:
            lines.append("## Parameters")
            lines.append("")
            for pname, pinfo in props.items():
                ptype = pinfo.get("type", "any")
                pdesc = pinfo.get("description", "")
                req = " (required)" if pname in required else ""
                line = f"- `{pname}` ({ptype}){req}"
                if pdesc:
                    line += f" — {pdesc}"
                lines.append(line)
        return "\n".join(lines)

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        if context is None or getattr(context, "agent", None) is None:
            return ToolResult(
                error="Trigger setup requires a ToolContext with an attached agent.",
                exit_code=1,
            )

        # Adapter-level names must not leak into trigger constructor arguments.
        args = dict(args)
        requested_id = args.pop("name", None) or None
        if isinstance(requested_id, str):
            requested_id = requested_id.strip() or None

        missing = self._missing_required_args(args)
        if missing:
            return ToolResult(
                error=(
                    f"Missing required arg(s) for {self.tool_name}: "
                    f"{', '.join(sorted(missing))}"
                ),
                exit_code=1,
            )

        try:
            trigger = self._cls.from_setup_args(args)
        except Exception as e:  # noqa: BLE001
            return ToolResult(
                error=f"Failed to build {self._cls.__name__}: {e}",
                exit_code=1,
            )

        try:
            self._cls.post_setup(trigger, context)
        except Exception as e:  # noqa: BLE001
            return ToolResult(
                error=f"post_setup failed for {self._cls.__name__}: {e}",
                exit_code=1,
            )

        try:
            trigger_id = await context.agent.trigger_manager.add(
                trigger, trigger_id=requested_id
            )
        except ValueError as e:
            return ToolResult(
                error=(f"Failed to register trigger with name={requested_id!r}: {e}"),
                exit_code=1,
            )
        except Exception as e:  # noqa: BLE001
            return ToolResult(
                error=f"Failed to register trigger: {e}",
                exit_code=1,
            )

        logger.info(
            "Trigger installed",
            trigger_id=trigger_id,
            trigger_class=self._cls.__name__,
            tool_name=self.tool_name,
        )

        return ToolResult(
            output=f"Set, id {trigger_id}. delete_trigger with it ends it.",
            exit_code=0,
            metadata={
                "trigger_id": trigger_id,
                "trigger_class": self._cls.__name__,
            },
        )

    def _missing_required_args(self, args: dict[str, Any]) -> set[str]:
        schema = self._cls.setup_param_schema or {}
        required = schema.get("required", []) if isinstance(schema, dict) else []
        return {
            name for name in required if name not in args or args[name] in (None, "")
        }
