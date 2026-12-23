"""Laboratory layer — cross-node coordination for KohakuTerrarium.

The Laboratory layer coordinates creatures across nodes and exposes
point-to-point channels, publish-subscribe topics, application messages,
and node configuration.

Transport, framing, and coordination modules under
:mod:`kohakuterrarium.laboratory._internal` are implementation details;
user code should import the public API from this package.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "ClientConfig": "kohakuterrarium.laboratory.config",
    "HostConfig": "kohakuterrarium.laboratory.config",
    "AppMessage": "kohakuterrarium.laboratory._internal.app.app",
    "AppMessageError": "kohakuterrarium.laboratory._internal.app.app",
    "ExtensionHandler": "kohakuterrarium.laboratory._internal.app.app",
    "ExtensionNotFoundError": "kohakuterrarium.laboratory._internal.app.app",
    "AckTimeoutError": "kohakuterrarium.laboratory.verbs",
    "Channel": "kohakuterrarium.laboratory.verbs",
    "LabNode": "kohakuterrarium.laboratory.verbs",
    "Topic": "kohakuterrarium.laboratory.verbs",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
