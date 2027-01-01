"""``llm/media``: pictures of this computer are sent along, others stay a link."""

import base64
import io
import os
from copy import deepcopy

import pytest
from PIL import Image

from kohakuterrarium.errors import MediaReferenceError
from kohakuterrarium.llm.media import artifacts
from kohakuterrarium.llm.media.artifacts import (
    file_reference_path,
    resolve_artifact_url,
    resolve_message_image_urls,
)
from kohakuterrarium.llm.media.reference import (
    current_media_session_path,
    resolve_session_image_urls,
    session_media_scope,
)
from tests.helpers.system.held import NOTHING, hold

KEPT = "/api/sessions/sid123/artifacts/"


def inline(data, mime="image/png"):
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Studio's folder of sessions, with the artifacts of ``sid123``."""
    monkeypatch.setattr(artifacts, "saved_sessions_dir", lambda: tmp_path / "default")
    kept = tmp_path / "default" / "sid123.artifacts"
    kept.mkdir(parents=True)
    return kept


@pytest.mark.parametrize("artifact", [False, True])
@pytest.mark.parametrize(
    ("image_format", "name"),
    [
        ("JPEG", "misnamed.png"),
        ("PNG", "misnamed.jpg"),
        ("GIF", "misnamed.png"),
        ("WEBP", "misnamed.png"),
        ("JPEG", "no-extension"),
    ],
)
def test_the_type_is_that_of_the_picture_and_not_of_the_name(
    folder, artifact, image_format, name
):
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), color=(4, 8, 16)).save(stream, format=image_format)
    path, data = folder / name, stream.getvalue()
    path.write_bytes(data)
    url = KEPT + name if artifact else path.as_uri()
    assert resolve_artifact_url(url) == inline(data, f"image/{image_format.lower()}")
    assert path.read_bytes() == data


@pytest.mark.parametrize(
    "name",
    ["image%20name.png", "image%25name.png", "image%2Fname.png", "a b.png", "图片.png"],
)
def test_a_name_is_read_exactly_and_never_the_file_beside_it(tmp_path, name):
    (tmp_path / "image name.png").write_bytes(b"another picture")
    picture = tmp_path / name
    picture.write_bytes(b"the picture")
    url = picture.resolve().as_uri()
    assert file_reference_path(url) == picture.resolve()
    assert resolve_artifact_url(url) == inline(b"the picture")


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/x.png",
        "data:image/png;base64,QUJD",
        "/api/sessions/onlysid",
        KEPT + "missing.png",
        "file://host/share/x.png",
        "file://127.0.0.1/share/x.png",
        "file://user@localhost/share/x.png",
        None,
    ],
)
def test_what_is_not_on_this_computer_stays_as_it_is(folder, url):
    assert file_reference_path(url) is None
    assert resolve_artifact_url(url) == url


def message(*parts):
    return [{"role": "user", "content": list(parts)}]


def image(url, **more):
    return {"type": "image_url", "image_url": {"url": url, **more}}


def test_only_the_address_of_a_local_picture_changes(folder):
    (folder / "pic.png").write_bytes(b"PNG")
    url = KEPT + "pic.png"
    local = image(url, detail="auto", vendor="keep")
    messages = message(
        {"type": "text", "text": url}, local, {"type": "image_url", "image_url": url}
    )
    before = deepcopy(messages)
    [sent] = resolve_message_image_urls(messages)
    assert sent["content"] == [
        {"type": "text", "text": url},
        image(inline(b"PNG"), detail="auto", vendor="keep"),
        {"type": "image_url", "image_url": inline(b"PNG")},
    ]
    assert messages == before
    for same in (
        [{"role": "user", "content": "plain text"}],
        message({"type": "text", "text": url}, image("data:image/png;base64,AAA")),
    ):
        assert resolve_message_image_urls(same) is same


@pytest.mark.parametrize("bare", [False, True])
@pytest.mark.parametrize("artifact", [False, True])
def test_a_missing_picture_is_an_error_and_not_left_out(folder, bare, artifact):
    url = KEPT + "gone.png" if artifact else (folder / "gone.png").as_uri()
    part = {"type": "image_url", "image_url": url if bare else {"url": url}}
    messages = message(part)
    with pytest.raises(MediaReferenceError, match="unavailable") as caught:
        resolve_message_image_urls(messages)
    assert url in str(caught.value)
    assert messages == message(part)


@pytest.mark.parametrize("role", ["user", "tool"])
@pytest.mark.parametrize("artifact", [False, True])
def test_a_missing_picture_is_words_once_the_model_has_answered(folder, role, artifact):
    url = KEPT + "gone.png" if artifact else (folder / "gone.png").as_uri()
    seen = {"role": role, "content": [{"type": "text", "text": "a"}, image(url)]}
    answer = {"role": "assistant", "content": "seen"}
    history = [seen, answer, {"role": "user", "content": "go on"}]
    before = deepcopy(history)
    [first, *others] = resolve_message_image_urls(history)
    kept, words = first["content"]
    assert kept == {"type": "text", "text": "a"}
    assert words["type"] == "text" and "gone.png" in words["text"]
    assert others == history[1:] and history == before
    with pytest.raises(MediaReferenceError, match="unavailable"):
        resolve_message_image_urls([*history, seen])
    # one the model made itself is nothing new to it, also in its newest answer
    made = {"role": "assistant", "content": seen["content"]}
    [first, _] = resolve_message_image_urls([made, history[-1]])
    assert first["content"] == [kept, words]


def test_a_session_elsewhere_has_its_own_pictures_and_no_others(tmp_path, folder):
    local = tmp_path / "other" / "own session.kohakutr"
    escape = "/api/sessions/%2E%2E%2Foutside/artifacts/pic.png"
    for place, data in (
        (local.with_suffix(".artifacts"), b"OWN"),
        (folder.with_name("own session.artifacts"), b"OF THE DEFAULT FOLDER"),
        (tmp_path / "outside.artifacts", b"OUTSIDE"),
    ):
        place.mkdir(parents=True)
        (place / "pic.png").write_bytes(data)
    url = "/api/sessions/own%20session/artifacts/pic.png"
    messages, own = message(image(url)), message(image(inline(b"OWN")))
    assert resolve_session_image_urls(messages, session_path=local) == own
    assert resolve_message_image_urls(messages, session_path=local) == own
    assert resolve_artifact_url(url, session_path=local) == inline(b"OWN")
    with session_media_scope(local):
        assert resolve_message_image_urls(messages) == own
        with session_media_scope(tmp_path / "missing" / "own session.kohakutr"):
            assert resolve_message_image_urls(messages, session_path=local) == own
            with pytest.raises(MediaReferenceError, match="unavailable"):
                resolve_message_image_urls(messages)
        assert current_media_session_path() == local
    assert current_media_session_path() is None
    for session in (None, local):
        with pytest.raises(MediaReferenceError, match="unavailable"):
            resolve_message_image_urls(message(image(escape)), session_path=session)


@pytest.mark.skipif(os.name != "nt", reason="other systems keep nobody from reading")
def test_a_picture_that_a_scanner_still_has_open_is_sent_along(folder):
    data = b"\x89PNG\r\n\x1a\n picture"
    (folder / "new.png").write_bytes(data)
    letting_go = hold(folder / "new.png", 0.2, NOTHING)
    assert resolve_artifact_url(KEPT + "new.png") == inline(data)
    letting_go.join()
