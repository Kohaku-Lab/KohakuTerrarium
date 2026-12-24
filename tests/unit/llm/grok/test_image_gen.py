"""``llm/grok/image_gen.py``: what a request for a picture sends, and what it refuses."""

import base64

import pytest

from kohakuterrarium.llm.grok.image_gen import GrokImageClient
from kohakuterrarium.llm.grok.media import GrokMediaResponse
from kohakuterrarium.llm.media import artifacts
from tests.unit.llm.grok.conftest import OPENCODE

ASK = {"prompt": "add a hat"}


def b64(data):
    return base64.b64encode(data).decode()


class Media:
    def __init__(self):
        self.calls = []

    async def request_json(self, method, path, *, payload, operation):
        self.calls.append((path, payload))
        made = {"mime_type": "image/jpeg", "revised_prompt": "revised"}
        data = {"data": [{"b64_json": b64(b"jpeg"), **made}]}
        return GrokMediaResponse(data=data, token=OPENCODE)


async def test_a_new_picture_comes_back_with_the_prompt_that_was_used():
    media = Media()
    args = {"model": "grok-imagine-image-2.0", "resolution": "2k", "quality": "medium"}
    [part] = await GrokImageClient(media=media).generate({**ASK, **args})
    [(path, payload)] = media.calls
    assert path == "images/generations"
    assert payload["model"] == "grok-imagine-image-2.0"
    assert (payload["resolution"], payload["response_format"]) == ("2k", "b64_json")
    assert part.url == f"data:image/jpeg;base64,{b64(b'jpeg')}"
    assert part.revised_prompt == "revised"


@pytest.fixture
def places(tmp_path, monkeypatch):
    """Pictures of this computer by the name a test gives them."""
    monkeypatch.setattr(artifacts, "saved_sessions_dir", lambda: tmp_path)
    kept = tmp_path / "sid.artifacts" / "source.png"
    kept.parent.mkdir()
    for path in (tmp_path / "image%20name.png", kept):
        path.write_bytes(b"local image")
    (tmp_path / "source.txt").write_text("not an image", encoding="utf-8")
    return {
        "file": (tmp_path / "image%20name.png").as_uri(),
        "artifact": "/api/sessions/sid/artifacts/source.png",
        "web": "https://img.test/a",
        "inline": "data:image/png;base64,QUJD",
        "missing file": (tmp_path / "missing.png").as_uri(),
        "missing artifact": "/api/sessions/sid/artifacts/missing.png",
        "other computer": "file://remote/share/source.png",
        "text": (tmp_path / "source.txt").as_uri(),
    }


@pytest.mark.parametrize("name", ["file", "artifact", "web", "inline"])
async def test_a_picture_to_change_is_sent_along_when_it_is_on_this_computer(
    places, name
):
    media, args = Media(), {**ASK, "image_url": places[name]}
    await GrokImageClient(media=media).edit(args)
    [(path, payload)] = media.calls
    local = f"data:image/png;base64,{b64(b'local image')}"
    url = local if name in ("file", "artifact") else places[name]
    assert path == "images/edits"
    assert payload["image"] == {"url": url, "type": "image_url"}
    assert args["image_url"] == places[name]


@pytest.mark.parametrize(
    "name", ["missing file", "missing artifact", "other computer", "text"]
)
async def test_what_is_no_picture_here_is_refused_before_the_request(places, name):
    media = Media()
    with pytest.raises(ValueError, match="image_url"):
        await GrokImageClient(media=media).edit({**ASK, "image_url": places[name]})
    assert media.calls == []


async def test_too_many_pictures_are_refused_before_the_request():
    media = Media()
    with pytest.raises(ValueError, match="between 1 and 10"):
        await GrokImageClient(media=media).generate({**ASK, "n": 11})
    assert media.calls == []
