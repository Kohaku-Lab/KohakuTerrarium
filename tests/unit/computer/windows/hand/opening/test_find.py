"""What the creature names is found, and only programs with an entrance get one."""

import sys

import pytest

from kohakuterrarium.computer.windows.hand.opening import find as module
from kohakuterrarium.computer.windows.hand.opening.find import (
    address_of,
    find,
    has_entrance,
)


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """Files of programs, by the path of each below the folder."""

    def make(*names):
        for name in names:
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text("")
        return tmp_path

    monkeypatch.setattr(module, "_program_for", lambda ending: None)
    return make


@pytest.mark.parametrize(
    ("files", "has"),
    [
        (("App.exe", "chrome_100_percent.pak", "resources/app.asar"), True),
        (("App.exe", "chrome_100_percent.pak", "resources/app/package.json"), True),
        # VS Code keeps all but its program in a folder of the version
        (("App.exe", "1a2b/chrome_100_percent.pak", "1a2b/resources/app/x"), True),
        (("App.exe", "chrome_100_percent.pak"), False),
        (("App.exe", "resources/app/x"), False),
    ],
)
def test_what_is_a_browser_underneath(installed, files, has):
    assert has_entrance(installed(*files) / "App.exe") is has


def test_a_browser_itself_keeps_its_entrance_shut(installed):
    folder = installed("chrome.exe", "chrome_100_percent.pak", "resources/app/x")
    assert not has_entrance(folder / "chrome.exe")


def test_addresses_paths_and_files(installed):
    folder = installed("tools/draw.exe", "a note.txt")
    page = find("https://example.com/a", "", folder)
    assert (page.thing, page.program) == ("https://example.com/a", None)
    draw = find("tools/draw.exe", "--new a.png", folder)
    assert (draw.program, draw.arguments) == (folder / "tools/draw.exe", "--new a.png")
    note = find('"a note.txt"', "", folder)
    assert (note.thing, note.program) == (str(folder / "a note.txt"), None)


def test_a_file_goes_to_its_program_when_that_has_an_entrance(installed, monkeypatch):
    folder = installed(
        *("App.exe", "chrome_100_percent.pak", "resources/app/x", "a note.md")
    )
    monkeypatch.setattr(module, "_program_for", lambda ending: folder / "App.exe")
    note = find("a note.md", "--wait", folder)
    assert note.program == folder / "App.exe"
    assert note.arguments == f'"{folder / "a note.md"}" --wait'


@pytest.mark.parametrize(
    ("text", "arguments", "address"),
    [
        ("https://example.com/a", "", "https://example.com/a"),
        ("chrome.exe", "", ""),
        ("chrome.exe", "example.com/b", "https://example.com/b"),
        ("chrome.exe", "http://127.0.0.1:8000", "http://127.0.0.1:8000"),
        ("a - page.html", "", "file:"),
        ("chrome.exe", '"a - page.html"', "file:"),
        # the creature wants something special of the user's own
        ("chrome.exe", "--incognito https://example.com", None),
        ("chrome.exe", "https://example.com --new-window", None),
        ("mailto:someone@example.com", "", None),
        ("a note.txt", "", None),
        ("draw.exe", "https://example.com", None),
    ],
)
def test_only_websites_go_to_the_browser_of_kohakuterrarium(
    installed, monkeypatch, text, arguments, address
):
    folder = installed("chrome.exe", "draw.exe", "a - page.html", "a note.txt")
    opens = {".html": folder / "chrome.exe"}
    monkeypatch.setattr(module, "_program_for", opens.get)
    if address == "file:":
        address = (folder / "a - page.html").resolve().as_uri()
    assert address_of(find(text, arguments, folder), folder) == address


@pytest.mark.skipif(sys.platform != "win32", reason="scripts on the path of Windows")
def test_a_command_for_the_console_leads_to_the_program_beside_it(
    installed, monkeypatch
):
    folder = installed("editor/kteditor.exe", "editor/bin/kteditor.cmd")
    monkeypatch.setenv("PATH", str(folder / "editor/bin"))
    assert find("kteditor", "", folder).program == folder / "editor/kteditor.exe"
