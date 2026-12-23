"""The reader with stand-ins for its two networks: what it makes of their answers."""

from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from kohakuterrarium.computer.places.protocol import UNREAD, Words
from kohakuterrarium.computer.shared import reader

numpy = pytest.importorskip("numpy")
SIGNS = list("Applynow儲存密碼")
INK = (255, 255, 255)


class Networks:
    """Finds white boxes; reads in each the text its height stands for."""

    def __init__(self):
        self.texts, self.read, self.sure = {}, 0, 0.99

    def InferenceSession(self, path, options, providers):
        finds = path.endswith(reader.FINDS)
        listed = {"character": "\n".join(SIGNS)}
        return SimpleNamespace(
            get_inputs=lambda: [SimpleNamespace(name="x")],
            get_modelmeta=lambda: SimpleNamespace(custom_metadata_map=listed),
            run=lambda _, feed: [(self.find if finds else self.spell)(feed["x"])],
        )

    def SessionOptions(self):
        return SimpleNamespace(add_session_config_entry=lambda *_: None)

    def find(self, wave):
        return (wave[:, :1] > 0).astype(numpy.float32)

    def spell(self, wave):
        """One sign for each third answer, from the left end of the line on."""
        self.read += len(wave)
        out = numpy.zeros((len(wave), wave.shape[3] // 8, len(SIGNS) + 2))
        out[:, :, 0] = 1
        text = self.texts["now"]
        for at, sign in enumerate(text):
            number = 1 + (SIGNS.index(sign) if sign != " " else len(SIGNS))
            out[:, 1 + 3 * at, 0] = 0
            out[:, 1 + 3 * at, number] = self.sure
        return out


@pytest.fixture
def networks(monkeypatch):
    stand_in = Networks()
    monkeypatch.setattr(reader, "onnxruntime", stand_in)
    monkeypatch.setattr(reader, "numpy", numpy)
    return stand_in


@pytest.fixture
def opened(networks, tmp_path):
    for name in (reader.FINDS, reader.READS):
        (tmp_path / name).write_bytes(b"")
    return reader.open_reader(tmp_path)


def screen(*boxes):
    image = Image.new("RGB", (1024, 768))
    for x, y, width, height in boxes:
        box = (x, y, x + width - 1, y + height - 1)
        ImageDraw.Draw(image).rectangle(box, fill=INK)
    return image


def test_without_the_networks_or_their_packages_there_is_no_reader(
    monkeypatch, tmp_path
):
    assert reader.open_reader(tmp_path) is None
    for name in (reader.FINDS, reader.READS):
        (tmp_path / name).write_bytes(b"damaged")
    assert reader.open_reader(tmp_path) is None
    monkeypatch.setattr(reader, "onnxruntime", None)
    assert reader.open_reader(tmp_path) is None


def test_a_line_and_its_words_stand_where_they_are_on_the_screen(opened, networks):
    networks.texts["now"] = "Apply now"
    (line,) = opened.lines(screen((100, 200, 240, 20)), left=1000, top=500)
    assert line["text"] == "Apply now"
    assert line["x"] <= 1100 and line["x"] + line["width"] >= 1340
    assert line["y"] <= 700 and line["y"] + line["height"] >= 720
    first, second = line["parts"]
    assert (first["text"], second["text"]) == ("Apply", "now")
    assert line["x"] <= first["x"] and first["x"] + first["width"] < second["x"]
    # signs stand at even distances: 5, a space and 3 of them
    pitch = second["width"] / 3
    assert first["width"] == pytest.approx(5 * pitch, abs=3)
    assert second["x"] - first["x"] == pytest.approx(6 * pitch, abs=3)


def test_boxes_that_touch_at_a_corner_are_one_line_and_others_are_not(opened):
    joined = opened.find(screen((100, 100, 50, 20), (150, 120, 50, 20)))
    apart = opened.find(screen((100, 100, 50, 20), (400, 100, 50, 20)))
    assert (len(joined), len(apart)) == (1, 2)


def test_signs_without_spaces_have_a_place_each(opened, networks):
    networks.texts["now"] = "儲存密碼"
    (line,) = opened.lines(screen((100, 200, 80, 20)))
    parts = line["parts"]
    assert [part["text"] for part in parts] == list("儲存密碼")
    for left, right in zip(parts, parts[1:]):
        assert abs(left["x"] + left["width"] - right["x"]) <= 1


@pytest.mark.parametrize(
    ("text", "sure", "width", "said"),
    [
        ("now", 0.99, 60, ["now"]),
        ("now", 0.2, 30, []),
        ("now", 0.2, 200, [UNREAD]),
        ("n", 0.99, 400, [UNREAD]),
        ("n", 0.99, 20, ["n"]),
        ("n", 0.7, 20, []),
    ],
    ids=["sure", "a blot", "unsure line", "long, one sign", "one sign", "an icon"],
)
def test_what_is_said_of_a_line_follows_how_surely_it_was_read(
    opened, networks, text, sure, width, said
):
    networks.texts["now"], networks.sure = text, sure
    lines = opened.lines(screen((100, 200, width, 20)))
    assert [Words(**line).shown for line in lines] == said


def test_only_what_changed_is_read_again(opened, networks):
    networks.texts["now"] = "now"
    first = screen((100, 100, 60, 20), (100, 300, 70, 20))
    before = opened.lines(first)
    assert networks.read == 2
    assert opened.lines(first.copy()) == before and networks.read == 2
    opened.lines(screen((100, 100, 60, 20), (100, 300, 90, 20)))
    assert networks.read == 3
    # the same picture taken from another part of the screen stands elsewhere
    moved, _ = opened.lines(first, left=50)
    assert moved["x"] == before[0]["x"] + 50
