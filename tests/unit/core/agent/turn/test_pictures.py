"""A picture that waits for its turn becomes a file; nothing said is lost over it."""

import pytest

from kohakuterrarium.core.agent.turn.pictures import keep_waiting_pictures
from kohakuterrarium.core.event_inbox import EventEnvelope, EventInbox
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.llm.message import ImagePart

PICTURE = "data:image/png;base64,QUJD"


class Folder:
    """A session folder in which ``write`` happens as a file is written."""

    path = "talk.kohakutr"

    def __init__(self, folder, write):
        self.folder, self.write = folder / "talk.artifacts", write

    async def run(self, act, *args):
        return act(*args)

    def write_artifact(self, name, data):
        self.write()
        return self.folder / name


def _inbox():
    event = create_user_input_event([ImagePart(url=PICTURE)], pending_id="m1")
    inbox = EventInbox()
    inbox.put(EventEnvelope(event=event))
    return inbox


@pytest.mark.timeout(20)
async def test_an_edit_during_the_write_wins(tmp_path):
    inbox = _inbox()
    folder = Folder(tmp_path, lambda: inbox.edit("m1", "Never mind."))
    await keep_waiting_pictures(inbox, folder)
    [waiting] = inbox.envelopes()
    assert waiting.event.content == "Never mind."


@pytest.mark.timeout(20)
async def test_a_full_disk_keeps_the_message(tmp_path):
    def full():
        raise OSError("no space left")

    inbox = _inbox()
    await keep_waiting_pictures(inbox, Folder(tmp_path, full))
    [waiting] = inbox.envelopes()
    assert waiting.event.content[0].url == PICTURE
