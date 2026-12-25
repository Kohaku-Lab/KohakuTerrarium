"""Rich CLI mode — inline three-layer model (scrollback / live region / composer).

Exposes the application orchestrator and its input/output modules.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "RichCLIApp": "kohakuterrarium.terminal.rich.app.app",
    "RichCLIInput": "kohakuterrarium.terminal.rich.input",
    "RichCLIOutput": "kohakuterrarium.terminal.rich.output",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
