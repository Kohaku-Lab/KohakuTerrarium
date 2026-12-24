"""Pictures nobody has checked: what is refused, and what of them reaches the page."""

import io
import zipfile

import pytest
from PIL import Image

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.looks.made import MadeLooks
from kohakuterrarium.looks.made.clip import read_clip
from kohakuterrarium.looks.made.faults import LookFault
from kohakuterrarium.looks.made.limits import PICTURE_BYTES
from kohakuterrarium.looks.made.package import read_package
from tests.helpers.look_files import drawing, package

STILL = drawing()


def locked(content: bytes) -> bytes:
    """The same package, marked as encrypted."""
    changed = bytearray(content)
    changed[6] |= 1
    changed[content.index(b"PK\x01\x02") + 8] |= 1
    return bytes(changed)


def long_form(content: bytes) -> bytes:
    """The same package, with the mark of a list too long for the usual form."""
    end = content.rindex(b"PK\x05\x06")
    return content[:end] + b"PK\x06\x07" + bytes(16) + content[end:]


@pytest.mark.parametrize(
    "content, code",
    [
        pytest.param(b"", "zip_broken", id="empty"),
        pytest.param(package({"still.png": STILL})[:-9], "zip_broken", id="cut"),
        pytest.param(
            package({"still.png": STILL}, zipfile.ZIP_LZMA), "zip_broken", id="lzma"
        ),
        pytest.param(locked(package({"still.png": STILL})), "zip_locked", id="locked"),
        pytest.param(
            package({f"{at}.png": b"" for at in range(501)}), "zip_files", id="many"
        ),
        pytest.param(
            package({f"{at}{'x' * 250}": b"" for at in range(3000)}),
            "zip_files",
            id="a-list-that-fills-the-memory",
        ),
        pytest.param(
            long_form(package({"still.png": STILL})), "zip_files", id="long-form"
        ),
        pytest.param(package({"cat.png": STILL}), "nothing_known", id="other-names"),
        pytest.param(package({"a/cat.model3.json": b"{}"}), "live2d", id="live2d"),
    ],
)
def test_a_package_that_is_of_no_use(content, code):
    with pytest.raises(LookFault) as refused:
        read_package(content)
    assert refused.value.code == code


def test_only_the_known_names_of_a_package_are_read():
    found, unused = read_package(
        package(
            {
                "../../still.PNG": STILL,
                "Cat/working.gif": bytes(PICTURE_BYTES + 1),
                "__MACOSX/Cat/._still.png": b"x",
                "still.webp": b"second",
                "sleeping.exe": b"x",
            }
        )
    )
    assert found["still"] == ("still.PNG", STILL)
    # Unpacked it would be larger than a picture may be.
    assert found["work"][1].code == "heavy"
    assert set(found) == {"still", "work"}
    assert unused == ["still.webp", "sleeping.exe"]


@pytest.mark.parametrize(
    "content, code",
    [
        pytest.param(b"<svg onload='alert(1)'/>", "not_picture", id="svg"),
        pytest.param(drawing("BMP"), "not_picture", id="another-format"),
        pytest.param(STILL[:120], "broken", id="cut-png"),
        pytest.param(drawing("GIF", 9)[:400], "broken", id="cut-gif"),
        pytest.param(drawing(canvas=(4097, 8), box=(0, 0, 8, 8)), "wide", id="wide"),
        pytest.param(
            drawing("GIF", 301, (8, 8), (0, 0, 8, 8)), "long", id="many-frames"
        ),
        pytest.param(
            drawing("WEBP", 30, (3700, 3700), (0, 0, 8, 8)), "too_much", id="too-much"
        ),
        pytest.param(drawing(box=(0, 0, 1, 1))[:0], "not_picture", id="nothing"),
    ],
)
def test_a_picture_that_is_refused(content, code):
    with pytest.raises(LookFault) as refused:
        read_clip(content)
    assert refused.value.code == code


@pytest.mark.parametrize("kind", ["GIF", "PNG", "WEBP"])
def test_a_clip_keeps_its_time_with_fewer_frames(kind):
    clip = read_clip(drawing(kind, 24, ms=20))
    assert sum(clip.ms) == 24 * 20
    assert len(clip.frames) == len(clip.ms) == 8
    assert clip.box == (0.3, 0.4, 0.7, 0.9)


def test_a_figure_keeps_its_size_and_place_from_one_picture_to_the_next(tmp_path):
    drafts = MadeLooks([tmp_path]).drafts
    draft = drafts.begin()["id"]
    # On the same canvas she stretches to twice her height, on another she fills it.
    drafts.put(draft, "still", "a", drawing(box=(30, 50, 70, 90)))
    drafts.put(draft, "work", "b", drawing("GIF", 2, box=(20, 40, 70, 90)))
    shown = drafts.put(
        draft, "wait", "c", drawing("GIF", 2, (400, 100), (0, 50, 50, 100))
    )
    loops = shown["look"]["loops"]
    assert (loops["work"]["width"], loops["work"]["height"]) == (1.5, 1.25)
    assert (loops["wait"]["width"], loops["wait"]["height"]) == (1, 1)


def test_what_is_served_is_drawn_anew_and_a_name_is_never_a_path(tmp_path):
    looks = MadeLooks([tmp_path / "looks"])
    hidden = b"<script>alert(1)</script>"
    draft = looks.drafts.begin()["id"]
    looks.drafts.put(draft, "still", "still.png", STILL + hidden)
    with pytest.raises(InvalidRequestError):
        looks.keep(draft, "Cat")
    looks.drafts.put(draft, "work", "working.gif", drawing("GIF", 3) + hidden)
    look = looks.keep(draft, "../\u202e貓 Cat\n")
    assert (look["id"], look["name"]) == ("own-cat", "../貓 Cat")
    folder = tmp_path / "looks" / look["id"]
    assert folder.is_dir()
    for path in folder.glob("*.webp"):
        content = path.read_bytes()
        assert hidden not in content
        with Image.open(io.BytesIO(content)) as image:
            assert image.format == "WEBP"
    # One that somebody damaged does not take the others with it.
    (tmp_path / "looks" / "own-dog").mkdir()
    (tmp_path / "looks" / "own-dog" / "look.json").write_text("{}")
    assert [one["id"] for one in looks.all()] == ["own-cat"]
    for name in ("../own-cat", "own-cat/..", "own-", "drafts", "draft-../own-cat"):
        with pytest.raises(NotFoundError):
            looks.picture(name, "still")
        with pytest.raises(NotFoundError):
            looks.remove(name)
    with pytest.raises(NotFoundError):
        looks.picture("own-cat", "../own-cat/look")
