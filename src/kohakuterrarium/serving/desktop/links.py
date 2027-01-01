"""Open links outside the desktop window and keep the window on the app origin.

The embedded webview has no back button and, on some platforms, loads a new-window
request into the app's own view. The frontend therefore hands external links to
``open_external`` and shows backend files in-app; if a page still escapes,
:class:`AppLinks` brings the window back to the app, opening a foreign page in
the system browser first. A page that the server lets in no more, because KT was started
again, asks for :meth:`AppLinks.open_page_again`.
"""

from urllib.parse import urldefrag, urlsplit

from kohakuterrarium.serving.running_page import page_address
from kohakuterrarium.utils.browser_page import shown_in_browser
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

OPENABLE_SCHEMES = frozenset({"http", "https", "mailto"})
_WEB_SCHEMES = frozenset({"http", "https"})
BACKEND_PATH_PREFIXES = ("/api/", "/ws/")


def is_openable(url: object) -> bool:
    """Return whether the system may be asked to open ``url``."""
    return isinstance(url, str) and urlsplit(url).scheme.lower() in OPENABLE_SCHEMES


def _origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme.lower(), parts.netloc.lower()


def is_foreign(current: str | None, home: str | None) -> bool:
    """Return whether ``current`` is a web page outside the app at ``home``."""
    if not current or not home:
        return False
    scheme, _ = _origin(current)
    return scheme in _WEB_SCHEMES and _origin(current) != _origin(home)


def is_backend_resource(current: str | None, home: str | None) -> bool:
    """Return whether ``current`` is a backend file or endpoint on the app's origin."""
    if not current or not home:
        return False
    scheme, _ = _origin(current)
    if scheme not in _WEB_SCHEMES or _origin(current) != _origin(home):
        return False
    return urlsplit(current).path.startswith(BACKEND_PATH_PREFIXES)


def open_external(url: str) -> bool:
    """Open an http(s) or mailto link in the system browser; refuse other schemes."""
    if not is_openable(url):
        logger.warning("refused to open non-web link", scheme=urlsplit(str(url)).scheme)
        return False
    return shown_in_browser(url)


class AppLinks:
    """Expose link opening to the page and recover when the window leaves the app."""

    def __init__(self, window):
        self._window = window
        self._home: str | None = None

    def attach(self) -> None:
        self._window.expose(open_external, self.open_page_again)
        self._window.events.loaded += self._on_loaded

    @property
    def home(self) -> str | None:
        """The address of the app's page, once its server runs."""
        return self._home

    def set_home(self, url: str) -> None:
        self._home = url

    def open_page_again(self) -> bool:
        """Load the page of the KT that runs at the app's address now; whether it let us in."""
        port = urlsplit(self._home or "").port
        page = page_address(port) if port else ""
        if not page:
            return False
        self._show(page)
        return True

    def _show(self, page: str) -> None:
        """Load ``page``, anew where the window shows it already.

        Windows takes an address it shows for loaded, and the page then waits without end.
        """
        try:
            shown = urldefrag(self._window.run_js("location.href") or "").url
        except Exception as exc:
            logger.debug("The window does not say what it shows", error=repr(exc))
            shown = ""
        if shown == page:
            self._window.run_js("location.reload()")
        else:
            self._window.load_url(page)

    def _on_loaded(self) -> None:
        try:
            current = self._window.get_current_url()
        except Exception:
            return
        if is_backend_resource(current, self._home):
            self._return_to_app()
            return
        if not is_foreign(current, self._home):
            return
        open_external(current)
        self._return_to_app()

    def _return_to_app(self) -> None:
        try:
            went_back = self._window.evaluate_js(
                "history.length > 1 ? (history.back(), true) : false"
            )
        except Exception:
            went_back = False
        if went_back is not True and self._home:
            self._window.load_url(self._home)
