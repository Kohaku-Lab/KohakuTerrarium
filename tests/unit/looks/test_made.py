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
from tests.helpers.packages.look_files import EXAMPLE, drawing, package, without_webp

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
        pytest.param(package({"cat.txt": b"x"}), "nothing_known", id="no-picture"),
        pytest.param(
            package({"a/cat.model3.json": b"{}", "a/texture_00.png": STILL}),
            "live2d",
            id="live2d",
        ),
    ],
)
def test_a_package_that_is_of_no_use(content, code):
    with pytest.raises(LookFault) as refused:
        read_package(content)
    assert refused.value.code == code


OTHER = drawing(box=(10, 10, 60, 90))


@pytest.mark.parametrize(
    "files, parts, unused",
    [
        pytest.param({"cat.png": STILL}, {"still": "cat.png"}, [], id="one-picture"),
        pytest.param(
            {"idle.gif": STILL, "a/wave.png": OTHER},
            {"still": "idle.gif", "idle": "idle.gif", "act-1": "wave.png"},
            [],
            id="a-loop-for-the-still-one",
        ),
        pytest.param(
            {
                "still.png": STILL,
                "\u958b\u5fc3.png": OTHER,
                "b/\u958b\u5fc3.gif": STILL,
            },
            {"still": "still.png", "act-1": "\u958b\u5fc3.png"},
            ["\u958b\u5fc3.gif"],
            id="one-name-twice",
        ),
    ],
)
def test_every_picture_of_a_package_has_a_place(files, parts, unused):
    found, left = read_package(package(files))
    assert {part: name for part, (name, _) in found.items()} == parts
    assert left == unused


def test_a_look_of_one_picture_and_its_acts(tmp_path):
    looks = MadeLooks([tmp_path])
    draft = looks.drafts.begin(package({"cat.png": STILL}))["id"]
    looks.drafts.put(draft, "act", "Glad.png", OTHER)
    looks.drafts.put(draft, "act", "in the sun.png", STILL)
    # The same name again is the same act.
    looks.drafts.put(draft, "act", "in the sun.gif", drawing("GIF", 3))
    look = looks.keep(draft, "Cat")
    assert look["acts"] == {
        "act-1": {"title": "Glad", "mood": "glad"},
        "act-2": {"title": "in the sun", "mood": "idle"},
    }
    assert len(look["loops"]["act-2"]["ms"]) == 3
    assert looks.picture("own-cat", "act-2").is_file()
    assert looks.acts("own-cat") == {"Glad": "act-1", "in the sun": "act-2"}


def test_only_the_known_names_of_a_package_are_read():
    found, unused = read_package(
        package(
            {
                "../../still.PNG": STILL,
                "Cat/working.gif": bytes(PICTURE_BYTES + 1),
                "__MACOSX/Cat/._still.png": b"x",
                "still.webp": b"second",
                "sleeping.exe": b"x",
                "readme.txt": b"x",
            }
        )
    )
    assert found["still"] == ("still.PNG", STILL)
    # Unpacked it would be larger than a picture may be.
    assert found["work"][1].code == "heavy"
    assert set(found) == {"still", "work"}
    assert unused == ["still.webp", "sleeping.exe", "readme.txt"]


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
        pytest.param(drawing(box=(0, 0, 1, 1))[:0], "not_picture", id="nothing"),
    ],
)
def test_a_picture_that_is_refused(content, code):
    _is_refused(content, code)


def test_a_picture_that_would_fill_the_memory_is_refused():
    black, white = (Image.new("1", (3700, 3700), colour) for colour in (0, 1))
    out = io.BytesIO()
    black.save(out, "GIF", save_all=True, append_images=[white, black] * 14 + [white])
    _is_refused(out.getvalue(), "too_much")


def _is_refused(content, code):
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


@pytest.mark.parametrize("on_a_phone", [False, True])
def test_the_example_becomes_a_look_that_moves(monkeypatch, tmp_path, on_a_phone):
    webp = drawing("WEBP", 3)
    if on_a_phone:
        without_webp(monkeypatch)
    looks = MadeLooks([tmp_path])
    draft = looks.drafts.begin(EXAMPLE.read_bytes())
    assert not any("fault" in one for one in draft["parts"].values())
    act = looks.drafts.put(draft["id"], "act", "Glad.webp", webp)["parts"]["act-1"]
    assert act.get("fault", {}).get("code") == ("no_webp" if on_a_phone else None)
    look = looks.keep(draft["id"], "Cat")
    kind = "PNG" if on_a_phone else "WEBP"
    for name in ("still", "face", "work", "wait", "idle", "sleep"):
        with Image.open(looks.picture("own-cat", name)) as image:
            assert image.format == kind
            if name in look["loops"]:
                loop = look["loops"][name]
                frame = image.width / loop["columns"]
                assert len(loop["ms"]) > 1 and frame.is_integer()
    looks.remove("own-cat")
    assert looks.all() == []


def test_what_is_served_is_drawn_anew_and_a_name_is_never_a_path(tmp_path):
    looks = MadeLooks([tmp_path / "looks"])
    hidden = b"<script>alert(1)</script>"
    draft = looks.drafts.begin()["id"]
    with pytest.raises(InvalidRequestError):
        looks.keep(draft, "Cat")
    looks.drafts.put(draft, "still", "still.png", STILL + hidden)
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
