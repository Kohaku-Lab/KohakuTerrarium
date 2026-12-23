"""``BrowserSession``: one lazily launched browser shared by the browser tools."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "BrowserResult": "kohakuterrarium.browser.session.types",
    "BrowserSession": "kohakuterrarium.browser.session.assembly",
}

__all__ = sorted(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
