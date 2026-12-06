"""Unit tests for :mod:`kohakuterrarium.core.agent.turn.mid_turn`."""

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.core.agent.turn.mid_turn import AgentMidTurnMixin

_IMAGE_URL = "data:image/png;base64," + "A" * 4000


def _resolve(event):
    return AgentMidTurnMixin._resolve_injected_content(object(), event)


class TestResolveInjectedContent:
    def test_prompt_event_with_media_keeps_the_image_part(self):
        event = TriggerEvent(
            type="channel_message",
            content=[ImagePart(url=_IMAGE_URL)],
            prompt_override="[inbox] carol: look",
        )
        resolved = _resolve(event)
        assert resolved[0]["type"] == "text"
        assert resolved[0]["text"].startswith("[inbox] carol: look")
        assert "AAAA" not in resolved[0]["text"]
        assert [p["image_url"]["url"] for p in resolved[1:]] == [_IMAGE_URL]

    def test_prompt_event_with_text_content_is_the_prompt(self):
        event = TriggerEvent(
            type="channel_message", content="raw", prompt_override="[inbox] carol: raw"
        )
        assert _resolve(event) == "[inbox] carol: raw"
