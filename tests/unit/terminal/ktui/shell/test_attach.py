"""What ktui makes of an attached file."""

import os
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.core.incoming.pointing import is_pointing, pointing_text
from kohakuterrarium.terminal.ktui.dropped import dropped_images
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.remote.files import RemoteFiles
from kohakuterrarium.terminal.ktui.shell import attach


def _picture(path, size=(300, 200)):
    Image.effect_noise(size, 90).convert("RGB").save(path, "PNG")
    return path


class Screen:
    """What ktui shows of its attachments: the chips and the notices."""

    def __init__(self, root, **given):
        self.chips, self.said, self.jobs = [], [], []
        self.composer = SimpleNamespace(update=self._update)
        self.app = SimpleNamespace(notify=lambda text, kind="": self.said.append(text))
        self.chrome = SimpleNamespace(channel=None)
        self.palette = SimpleNamespace(close=lambda: None)
        self.messages = SimpleNamespace(editing=None)
        self.keys = SimpleNamespace(refresh=lambda: None)
        self.focus_id = "ann"
        self.focused = SimpleNamespace(
            agent=SimpleNamespace(workspace=SimpleNamespace(get=lambda: str(root))),
            view=SimpleNamespace(usage=Usage(given=given)),
        )

    def _update(self, **changes):
        self.chips = changes.get("attachments", self.chips)

    def spawn(self, job):
        self.jobs.append(job)

    async def settled(self):
        jobs, self.jobs = self.jobs, []
        for job in jobs:
            await job


async def test_what_the_creature_does_not_get_is_told_before_sending(tmp_path):
    screen = Screen(tmp_path, pictures=False, whole_text=8, lines=9, line_chars=9)
    helper = attach.ComposerHelper(screen)
    (tmp_path / "short.txt").write_text("hello")
    (tmp_path / "long.txt").write_text("hello " * 10)
    (tmp_path / "song.mp3").write_bytes(b"ID3")
    _picture(tmp_path / "a.png")
    helper.attach("short.txt")
    await screen.settled()
    assert screen.said == []
    for name in ("long.txt", "song.mp3", "a.png"):
        screen.said.clear()
        helper.attach(name)
        await screen.settled()
        [told] = screen.said
        assert name in told
    assert [chip.split(" ")[0] for chip in screen.chips] == [
        "short.txt",
        "long.txt",
        "song.mp3",
        "a.png",
    ]


async def test_files_belong_to_the_conversation_they_were_attached_in(tmp_path):
    screen = Screen(tmp_path)
    helper = attach.ComposerHelper(screen)
    note = tmp_path / "note.txt"
    note.write_text("for ann")
    helper.attach("note.txt")
    screen.focus_id = "bob"
    helper.follow_conversation()
    assert screen.chips == []
    assert helper.content("hello", screen.focused) == "hello"
    screen.focus_id = "ann"
    helper.follow_conversation()
    _, part = helper.content("hello", screen.focused)
    await screen.settled()
    assert (part.path, part.name) == (str(note), "note.txt")


async def test_a_file_that_is_gone_stops_the_message_and_stays_attached(tmp_path):
    screen = Screen(tmp_path)
    helper = attach.ComposerHelper(screen)
    note = tmp_path / "note.txt"
    note.write_text("x")
    helper.add(note)
    await screen.settled()
    note.unlink()
    with pytest.raises(OSError):
        helper.content("hello", screen.focused)
    assert helper.files == [note]


class FarSession:
    """The session of a server that keeps what is uploaded to it."""

    def __init__(self):
        self.uploaded = []

    async def surely(self, ask):
        return await ask()

    async def upload(self, _creature_id, path):
        self.uploaded.append(path.name)
        return f"/srv/attachments/{path.name}"


async def test_a_message_to_a_server_carries_what_fits_and_uploads_the_rest(tmp_path):
    """Ten photos in one frame would end the connection."""
    session = FarSession()
    far = SimpleNamespace(session=session, creature_id="ann", pwd="/srv")
    screen = Screen(tmp_path)
    screen.focused.agent.files = files = RemoteFiles(far)
    helper = attach.ComposerHelper(screen)
    helper.add(tmp_path)
    assert helper.files == [], "a folder of this computer is not on the server"
    (tmp_path / "data.bin").write_bytes(b"\0\1")
    for number in range(4):
        photo = _picture(tmp_path / f"{number}.png")
        with photo.open("ab") as out:
            out.truncate(4 * 1024 * 1024)
        helper.add(photo)
    helper.add(tmp_path / "data.bin")
    await screen.settled()
    content = [part.to_dict() for part in helper.content("", screen.focused)]
    brought = await files.brought(content)
    assert [part["type"] for part in brought] == [
        "image_url",
        "image_url",
        "file",
        "file",
        "file",
    ]
    assert session.uploaded == ["2.png", "3.png"]
    assert brought[2]["file"]["path"] == "/srv/attachments/2.png"
    assert brought[4]["file"]["data_base64"] == "AAE="


async def test_a_named_file_sends_its_place_and_an_attached_one_too(tmp_path):
    root = tmp_path / "work"
    (root / "src").mkdir(parents=True)
    named, elsewhere = root / "src/cart.py", tmp_path / "other.txt"
    named.write_text("NAMED", "utf-8")
    elsewhere.write_text("ELSEWHERE", "utf-8")
    (root / "both.txt").write_text("BOTH", "utf-8")
    screen = Screen(root)
    helper = attach.ComposerHelper(screen)
    helper.add(root / "both.txt")
    await screen.settled()
    entry = screen.focused
    text = f"fix @src/cart.py, like @{elsewhere} and @both.txt, not @none.py"
    said, attached, *places = helper.content(text, entry)
    assert (said.text, attached.path) == (text, str(root / "both.txt"))
    assert all(map(is_pointing, places))
    assert [pointing_text(part.content) for part in places] == [
        "[file] The user points at src/cart.py",
        f"[file] The user points at {elsewhere.as_posix()}",
    ]
    assert helper.content("hello @none.py", entry) == "hello @none.py"


@pytest.fixture
def pictures(tmp_path):
    """The path of a picture, of one with a space in its name, and of a text."""
    paths = tmp_path / "one.png", tmp_path / "a shot.png", tmp_path / "note.txt"
    for path in paths:
        path.write_bytes(b"x")
    return paths


def test_the_path_of_a_picture_becomes_the_picture(pictures):
    one, shot, _note = pictures
    for written, found in (
        (str(one), [one]),
        (str(shot), [shot]),
        (f'"{shot}"', [shot]),
        (f"'{shot}' ", [shot]),
        (shot.as_uri(), [shot]),
        (f'"{shot}" {one}', [shot, one]),
        (f"{one}\n'{shot}'", [one, shot]),
    ):
        assert dropped_images("", written) == (found, ""), written
    assert dropped_images("look here", f"look {one}here") == ([one], "look here")
    assert dropped_images("look ", f"look {one}") == ([one], "look")


@pytest.mark.skipif(os.name == "nt", reason="a backslash is part of a path there")
def test_a_terminal_that_escapes_a_space(pictures):
    shot = pictures[1]
    written = str(shot).replace(" ", "\\ ")
    assert dropped_images("", written) == ([shot], "")


def test_other_text_with_a_path_in_it_stays_text(pictures, tmp_path):
    one, _shot, note = pictures
    for written in (
        str(note),
        "one.png",
        str(tmp_path / "gone.png"),
        f"open {one}",
        f"{one} {note}",
        str(tmp_path),
        "'",
    ):
        assert dropped_images("", written) == ([], written)
    assert dropped_images(f"{one}", f"{one}!") == ([], f"{one}!")


def test_after_an_at_stands_who_can_be_called_from_outside_the_team(tmp_path):
    offered = []
    screen = Screen(tmp_path)
    screen.composer = SimpleNamespace(
        update=lambda suggestions: offered.append([one["value"] for one in suggestions])
    )
    screen.multi, team = False, {"callable": [{"name": "Ruby"}, {"name": "Opal"}]}
    # A creature of the session has the name of one of them, and is meant.
    opal = SimpleNamespace(creature=SimpleNamespace(name="Opal"))
    screen.entries = {"opal": opal}
    screen.chrome = SimpleNamespace(
        channel=SimpleNamespace(name="team"),
        rooms=SimpleNamespace(states={"team": team}),
    )
    helper = attach.ComposerHelper(screen)
    for query in ("", "ru", "x"):
        helper.handle_change({"complete": {"query": query}})
    screen.chrome.channel = None
    helper.handle_change({"complete": {"query": "ru"}})
    assert offered == [["Ruby"], ["Ruby"], [], []]
