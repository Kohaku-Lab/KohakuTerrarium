"""``studio/chat/record.py``."""

import json

from kohakuterrarium.studio.chat.record import ChatRecord, Heard, Link, Place

SAID = {"text": "x", "key": "k", "values": {"a": "1"}}


def test_it_is_read_as_it_was_saved(tmp_path):
    path = tmp_path / "chat" / "door.json"
    record = ChatRecord.load(path)
    assert (record.links, record.places, record.heard) == ([], [], [])
    record.links = [Link("a1", "fake", name="Ruby", problems=[SAID])]
    record.places = [Place("a1", "7", "dm", kind="mine", people={"1": "Ann"}, sent=3)]
    record.heard = [Heard("chat:a1/7/9", "a1/7", 1.0, [{"id": "9"}], begun=True)]
    record.position = {"event": 5}
    record.save()
    again = ChatRecord.load(path)
    assert again == record
    assert again.place("a1/7").people == {"1": "Ann"} and again.mine() == again.places
    assert again.link("a1").token_name == "chat:fake:a1"


def test_fields_of_a_later_version_are_left_out(tmp_path):
    path = tmp_path / "door.json"
    path.write_text(json.dumps({"links": [{"id": "a", "app": "x", "new": 1}]}))
    assert ChatRecord.load(path).links == [Link("a", "x")]
    path.write_text(
        json.dumps({"links": [{"id": "a", "app": "x", "problems": ["No."]}]})
    )
    assert ChatRecord.load(path).links[0].problems[0]["text"] == "No."
    path.write_text("broken")
    assert ChatRecord.load(path).links == []
