"""What is kept of the chat apps, also by another version of KT."""

import json

from kohakuterrarium.studio.chat.record import ChatRecord, Heard, Link, Place


def test_everything_is_there_after_a_restart(tmp_path):
    record = ChatRecord.load(tmp_path / "chat" / "door.json")
    said = {"text": "x", "key": "k", "values": {"a": "1"}}
    record.links = [Link("a1", "fake", name="Ruby", problems=[said])]
    record.places = [Place("a1", "7", "dm", kind="mine", people={"1": "Ann"}, sent=3)]
    record.heard = [Heard("chat:a1/7/9", "a1/7", 1.0, [{"id": "9"}], begun=True)]
    record.position, record.outage = {"event": 5}, ["a1/7"]
    record.save()
    assert ChatRecord.load(record.path) == record


def test_what_can_be_read_is_read(tmp_path):
    path = tmp_path / "door.json"

    def links(**more):
        row = {"id": "a", "app": "x", **more}
        path.write_text(json.dumps({"links": [row]}))
        return ChatRecord.load(path).links

    assert links(new=1) == [Link("a", "x")], "a field of a later version"
    assert links(problems=["No."])[0].problems[0]["text"] == "No."
    path.write_text("broken")
    assert ChatRecord.load(path).links == []
