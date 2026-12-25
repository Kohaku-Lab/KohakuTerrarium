"""Sounds and videos in the requests of each service."""

import base64

import pytest

from kohakuterrarium.llm.codex.format import to_responses_input
from kohakuterrarium.llm.media import played
from kohakuterrarium.llm.media.played import within_request
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.recovery.recordings import refusal_of
from kohakuterrarium.llm.senses import senses_of
from kohakuterrarium.testing.llm import ScriptedLLM

DATA = base64.b64encode(b"RIFFsound").decode("ascii")
URL = f"data:audio/wav;base64,{DATA}"
GOOGLE_HEARS = {f"audio/{name}" for name in ("aac", "aiff", "flac", "m4a", "ogg")}
PIXEL = "data:image/jpeg;base64,/9j/"


def _sound(seconds: float = 3, size: int = 9) -> dict:
    meta = {"bytes": size, "start": 0, "seconds": seconds, "of": seconds}
    held = {"url": URL, "format": "wav"}
    return {"type": "input_audio", "input_audio": held, "meta": meta}


def _video() -> dict:
    frame = {"type": "image_url", "image_url": {"url": PIXEL}}
    meta = {"bytes": 9, "start": 0, "seconds": 3, "of": 3, "sound": _sound()}
    meta |= {"frames": [frame], "times": [0]}
    held = {"url": "data:video/mp4;base64,AAAA"}
    return {"type": "video_url", "video_url": held, "meta": meta}


def _asked(*parts: dict) -> dict:
    return {"role": "user", "content": [{"type": "text", "text": "Listen."}, *parts]}


def _round(*parts: dict) -> list[dict]:
    """A question and what a tool answered with ``parts``."""
    call = {"id": "c1", "type": "function"}
    call["function"] = {"name": "read", "arguments": "{}"}
    return [
        {"role": "user", "content": "Listen."},
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {"role": "tool", "tool_call_id": "c1", "content": list(parts)},
    ]


def test_the_responses_api_gets_a_sound_as_a_data_url():
    wanted = {"type": "input_audio", "audio_url": URL}
    (asked,) = to_responses_input([_asked(_sound())])
    assert asked["content"][-1] == wanted
    *_, answered = to_responses_input(_round(_sound()))
    assert answered["type"] == "function_call_output"
    assert answered["output"] == [wanted]


@pytest.mark.parametrize(
    ("url", "model", "extra", "gets"),
    [
        ("https://api.openai.com/v1", "gpt-audio-1.5", {}, {"audio"}),
        ("https://api.openai.com/v1", "gpt-6.3-astra", {}, set()),
        (
            "https://api.openai.com/v1",
            "gpt-6.3-astra",
            {"websocket_mode": True},
            {"audio"},
        ),
        (
            "https://generativelanguage.googleapis.com/v1beta/openai",
            "gemini-4-carbon",
            {},
            {"audio"},
        ),
        (
            "https://openrouter.ai/api/v1",
            "google/x",
            {},
            {"audio", "video", *GOOGLE_HEARS},
        ),
        ("https://openrouter.ai/api/v1", "openai/x", {}, {"audio", "video"}),
        ("http://127.0.0.1:8080/v1", "own", {}, {"audio", "video"}),
    ],
)
@pytest.mark.real_llm_provider
def test_each_service_gets_what_its_api_has_a_place_for(url, model, extra, gets):
    provider = OpenAIProvider(model=model, api_key="k", base_url=url, **extra)
    provider.takes = ("image", "audio", "video")
    assert senses_of(provider).played == gets


def test_who_says_what_a_model_takes():
    """The preset before the server, the server before the list of models."""
    llm = ScriptedLLM()
    llm.model = "google/gemini-4-carbon"
    llm.told_takes = ("image", "audio")
    assert senses_of(llm).sound and not senses_of(llm).video
    llm.takes = ()
    assert not senses_of(llm).pictures and not senses_of(llm).sound


def test_recordings_beyond_a_request_go_at_once_and_stay_away(monkeypatch):
    """Dropping one more with each turn would rewrite the beginning every time."""
    monkeypatch.setattr(played, "REQUEST_BYTES", 100)
    talk = [_asked(_sound(size=40)) for _ in range(5)]
    kept = [
        [m["content"][1]["type"] == "input_audio" for m in within_request(talk[:n])]
        for n in range(1, 6)
    ]
    assert kept == [
        [True],
        [True, True],
        [False, False, True],
        [False, False, True, True],
        [False, False, False, False, True],
    ]


@pytest.mark.parametrize(
    ("said", "sent", "kinds"),
    [
        ("This model does not support audio input", _sound(), {"audio"}),
        (
            "audio input is not supported - hint: provide the mmproj",
            _sound(),
            {"audio"},
        ),
        ("At most 0 video(s) may be provided in one prompt.", _video(), {"video"}),
        ("No endpoints found that support input audio", _sound(), {"audio"}),
        ("unsupported content[].type", _sound(), {"audio"}),
        ("Audio format not supported: the file is corrupted", _sound(), None),
        ("This model does not support audio input", {"type": "text", "text": ""}, None),
        ("The tool get_audio is not supported", {"type": "text", "text": ""}, None),
        ("max_tokens is not supported", _sound(), None),
    ],
)
def test_which_refusal_is_about_all_recordings(said, sent, kinds):
    refused = refusal_of(said, [_asked(sent)])
    assert (refused and set(refused.kinds)) == kinds
