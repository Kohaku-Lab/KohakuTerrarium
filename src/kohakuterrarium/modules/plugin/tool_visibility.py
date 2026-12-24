"""Per-request tool catalog visibility contributions for PluginManager."""

from kohakuterrarium.modules.plugin.base import PluginContext, ToolVisibility


def _intersect_names(
    left: frozenset[str] | None, right: frozenset[str] | None
) -> frozenset[str] | None:
    """Intersect two per-category name restrictions; None means unrestricted."""
    if left is None:
        return right
    if right is None:
        return left
    return left & right


def merge_visibility(
    current: ToolVisibility | None, extra: ToolVisibility
) -> ToolVisibility:
    """Merge an extra restriction into the running restriction set."""
    if current is None:
        return extra
    return ToolVisibility(
        allowed_tools=_intersect_names(current.allowed_tools, extra.allowed_tools),
        allowed_subagents=_intersect_names(
            current.allowed_subagents, extra.allowed_subagents
        ),
        hidden_tools=current.hidden_tools | extra.hidden_tools,
    )


class ToolVisibilityCollectorMixin:
    """Collect and merge enabled plugins' tool-visibility contributions."""

    def collect_tool_visibility(
        self, context: PluginContext | None = None
    ) -> ToolVisibility | None:
        """Merge per-plugin tool catalog restrictions.

        Multiple restrictions intersect per category so every contributor
        can only narrow, never widen, the catalog. Failing plugins are skipped.
        """
        context = context or self._load_context
        merged: ToolVisibility | None = None
        for plugin in self._applicable_plugins(context):
            name = getattr(plugin, "name", "unnamed")
            own = (context or PluginContext()).scoped(name)
            contributed = self.ask(plugin, "get_tool_visibility", own)
            if contributed is not None:
                merged = merge_visibility(merged, contributed)
        return merged
