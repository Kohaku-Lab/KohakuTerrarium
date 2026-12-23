from kohakuterrarium.core.conversation.conversation import Conversation


def test_history_token_tracks_replacement_not_appends():
    conv = Conversation()
    first = conv.history_token
    conv.append("user", "task")
    conv.append("assistant", "reply")
    conv.truncate_from(len(conv))
    assert conv.history_token is first
    conv.truncate_from(1)
    cut = conv.history_token
    assert cut is not first
    other = Conversation.from_json(conv.to_json())
    assert other.history_token is not cut
    conv.adopt_contents(other)
    adopted = conv.history_token
    assert adopted is not cut and adopted is not other.history_token
    conv.clear()
    assert conv.history_token is not adopted
