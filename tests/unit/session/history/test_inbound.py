"""Unit tests for ``session/history/inbound.py``."""

from kohakuterrarium.session.history.inbound import RESTARTED, as_shown


def test_the_note_of_a_restart_is_a_notice_however_it_is_stored():
    said = {"content": "[The server restarted.]", "event_id": 3, "turn_index": 2}
    notice = {"activity": "trigger_fired", "trigger_id": RESTARTED}
    for stored in (
        {"type": "user_input", "source": "resume", **said},
        {"type": "inbound_message", "notice": notice, **said},
    ):
        shown = as_shown(stored)
        assert (shown["type"], shown["trigger_id"]) == ("trigger_fired", RESTARTED)
        assert shown.items() >= said.items()


def test_what_the_user_wrote_stays_what_it_is():
    for source in ("web", "cli", ""):
        row = {"type": "user_input", "source": source, "content": "hello"}
        assert as_shown(row) is row


def test_a_message_that_an_earlier_version_cut_is_whole():
    message = "Look at the jars, 琥珀 🐉. " * 30 + "The end."
    read = f"[direct from anna] {message}"
    for shown, whole in ((message[:239] + "…", message), ("Short… one", "Short… one")):
        notice = {"activity": "wire_inbound", "from": "anna", "content_preview": shown}
        row = {"type": "inbound_message", "content": read, "notice": notice}
        assert as_shown(row)["content_preview"] == whole
