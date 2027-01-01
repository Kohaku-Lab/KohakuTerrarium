"""Link opening and recovery when the desktop window leaves the app."""

import webbrowser

import pytest

from kohakuterrarium.serving.desktop import links

HOME = "http://127.0.0.1:8001/"
PICTURE = f"{HOME}api/sessions/s/artifacts/exports/x/pose.jpg"


class _Loaded(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self


class _Window:
    """A window that shows ``current`` and reports it once ``AppLinks`` listens."""

    def __init__(self, current, history_back):
        self.current = current
        self.history_back = history_back
        self.exposed = []
        self.loaded_urls = []
        self.scripts = []
        self.events = type("Events", (), {"loaded": _Loaded()})()

    def expose(self, *functions):
        self.exposed.extend(functions)

    def get_current_url(self):
        if self.current is None:
            raise RuntimeError("window closed")
        return self.current

    def evaluate_js(self, script):
        self.scripts.append(script)
        return self.history_back

    def load_url(self, url):
        self.loaded_urls.append(url)


@pytest.fixture
def browser(monkeypatch):
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url: opened.append(url) or True)
    return opened


@pytest.mark.parametrize(
    "url, opens",
    [
        ("https://example.test/a", True),
        ("http://example.test", True),
        ("mailto:a@example.test", True),
        ("file:///etc/passwd", False),
        ("javascript:alert(1)", False),
        ("ms-msdt:/id PCWDiagnostic", False),
        ("vscode://x", False),
        ("relative/path", False),
        ("", False),
        (None, False),
    ],
)
def test_only_web_and_mail_links_open_in_the_system_browser(browser, url, opens):
    assert links.open_external(url) is opens
    assert browser == ([url] if opens else [])


@pytest.mark.parametrize(
    "current, foreign, resource",
    [
        ("https://example.test/", True, False),
        ("https://example.test/api/x", True, False),
        ("http://127.0.0.1:9999/api/x", True, False),
        ("http://localhost:8001/", True, False),
        (HOME, False, False),
        (f"{HOME}sessions?x=1", False, False),
        (f"{HOME}apidocs", False, False),
        (PICTURE, False, True),
        (f"{HOME}api/sessions/s/artifacts/a.zip?x=1", False, True),
        (f"{HOME}ws/logs", False, True),
        ("about:blank", False, False),
        ("data:text/html,hi", False, False),
        ("", False, False),
        (None, False, False),
    ],
)
def test_what_a_window_shows_is_told_apart(current, foreign, resource):
    assert links.is_foreign(current, HOME) is foreign
    assert links.is_backend_resource(current, HOME) is resource
    # Before the address of the app is known, nothing is either.
    assert not links.is_foreign(current, None)
    assert not links.is_backend_resource(current, None)


@pytest.mark.parametrize("history", [True, False])
@pytest.mark.parametrize(
    "current, opened, returns",
    [
        ("https://example.test/page", ["https://example.test/page"], True),
        (PICTURE, [], True),
        (f"{HOME}sessions/abc", [], False),
        (None, [], False),
    ],
)
def test_a_window_that_left_the_app_comes_back(
    browser, history, current, opened, returns
):
    window = _Window(current, history)
    app = links.AppLinks(window)
    app.attach()
    assert links.open_external in window.exposed
    app.set_home(HOME)
    (loaded,) = window.events.loaded
    loaded()
    assert browser == opened
    assert ["history.back" in script for script in window.scripts] == [True] * returns
    assert window.loaded_urls == [HOME] * (returns and not history)


class _WindowsWindow:
    """A window as on Windows: setting the address it shows already loads nothing."""

    def __init__(self, shown):
        self.shown, self.loads = shown, 0

    def run_js(self, script):
        if self.shown is None:
            raise RuntimeError("the page does not answer")
        self.loads += script == "location.reload()"
        return self.shown

    def load_url(self, url):
        self.loads += url != (self.shown or "").partition("#")[0]


@pytest.mark.parametrize(
    "shown", [HOME, f"{HOME}#top", f"{HOME}sessions/abc", "about:blank", None]
)
@pytest.mark.parametrize("page", [HOME, f"{HOME}?kt_launch=x"])
def test_the_page_is_loaded_again_whatever_the_window_shows(monkeypatch, shown, page):
    """Fault: no button of the window answers once its page was asked to open again."""
    monkeypatch.setattr(links, "page_address", lambda _port: page)
    window = _WindowsWindow(shown)
    app = links.AppLinks(window)
    app.set_home(HOME)
    assert app.open_page_again()
    assert window.loads == 1
