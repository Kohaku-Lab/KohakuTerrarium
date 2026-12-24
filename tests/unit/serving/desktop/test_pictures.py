"""Pictures that the page of ``kt app`` hands over: on the disk, and in their own window."""

import base64
from types import SimpleNamespace

import pytest

from kohakuterrarium.serving.desktop.pictures import Pictures

BYTES = b"\x89PNG\r\n picture"
DATA = base64.b64encode(BYTES).decode()


class _Event(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self

    def fire(self):
        for handler in list(self):
            handler()


class _Window:
    """A window whose save dialog answers ``place``."""

    def __init__(self, place=None, html=""):
        self.place, self.html, self.scripts, self.page = place, html, [], {}
        self.events = SimpleNamespace(loaded=_Event(), closed=_Event())
        self.is_open = True

    def expose(self, *functions):
        self.page.update({function.__name__: function for function in functions})

    def create_file_dialog(self, _kind, *, save_filename):
        return self.place and self.place(save_filename)

    def evaluate_js(self, script):
        self.scripts.append(script)

    def destroy(self):
        self.is_open = False
        self.events.closed.fire()


@pytest.fixture
def app():
    """The app window, and the picture windows that come beside it."""
    opened = []

    def create_window(_title, *, html, **_options):
        opened.append(_Window(html=html))
        return opened[-1]

    webview = SimpleNamespace(
        FileDialog=SimpleNamespace(SAVE=30), create_window=create_window
    )
    window = _Window()
    Pictures(window, webview).attach()
    return SimpleNamespace(window=window, opened=opened, **window.page)


@pytest.mark.parametrize("answer", [str, lambda path: (str(path),)])
def test_a_picture_is_written_where_the_user_says(app, tmp_path, answer):
    """The dialog answers a path on macOS and a tuple elsewhere."""
    app.window.place = lambda name: answer(tmp_path / name)
    assert app.save_picture({"fileName": "cat.png", "data": DATA}) == {"ok": True}
    assert (tmp_path / "cat.png").read_bytes() == BYTES


def test_a_picture_that_is_not_saved_says_why(app, tmp_path):
    spec = {"fileName": "cat.png", "data": DATA}
    assert app.save_picture(spec) == {"ok": False, "cancelled": True}
    app.window.place = lambda name: str(tmp_path / "gone" / name)
    assert app.save_picture(spec)["error"]
    assert app.save_picture({"fileName": "cat.png", "data": "?"})["error"]


def test_picture_windows_show_the_picture_and_close_with_the_app(app):
    spec = {"title": "<i>cat</i>", "type": "image/png", "data": DATA}
    assert app.open_picture_window(spec) and app.open_picture_window(spec)
    first, second = app.opened
    first.events.loaded.fire()
    assert f"data:image/png;base64,{DATA}" in first.scripts[0]
    assert "<i>" not in first.html
    first.destroy()
    app.window.events.closed.fire()
    assert not second.is_open


@pytest.mark.parametrize(
    "spec",
    [
        {"type": "text/html", "data": DATA},
        {"type": "image/png'+x+'", "data": DATA},
        {"type": "image/png", "data": "'; alert(1); '"},
        {"type": "image/png"},
    ],
)
def test_only_a_picture_reaches_the_script_of_its_window(app, spec):
    assert app.open_picture_window(spec) is False
    assert app.opened == []
