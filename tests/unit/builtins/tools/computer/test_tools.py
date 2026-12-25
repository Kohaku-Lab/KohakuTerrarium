"""What a model is told: schema by place, pictures or words, and plain refusals."""

import base64
import io

import pytest
from PIL import Image

from kohakuterrarium.builtins.tools.computer.common import NO_PLUGIN, SHOWN_WORDS
from kohakuterrarium.builtins.tools.computer.do import ComputerDoTool
from kohakuterrarium.builtins.tools.computer.look import ComputerLookTool
from kohakuterrarium.computer.access import COMPUTER_SERVICE
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import UNREAD, Desk, Words
from kohakuterrarium.computer.session.session import ComputerSession
from kohakuterrarium.computer.steps import run
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.tool.base import ToolContext
from tests.helpers.computer.fake_computer import FakePlace

CLICK = {"do": "click", "x": 5, "y": 5}


class Access:
    def __init__(self, sees=True):
        self.sees = sees
        self.place = FakePlace()
        self._session = ComputerSession(self.place, Desk("s1", "alice"))

    def places(self):
        return (self.place.id,)

    def session(self, place="", programs=None):
        if place not in ("", self.place.id):
            raise PlaceUnavailableError(f"there is no place {place!r} here")
        return self._session


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)


@pytest.fixture
def access():
    return Access()


async def call(tool, access, *, agent=None, subagent="", **args):
    services = {COMPUTER_SERVICE: access} if access is not None else {}
    context = ToolContext(
        agent_name="alice",
        session=None,
        working_dir=None,
        agent=agent,
        subagent=subagent,
        runtime_services=services,
    )
    return await tool.execute(args, context=context)


def told(result) -> str:
    return "\n".join(p.text for p in result.output if isinstance(p, TextPart))


def _opened(part):
    data = part.url.partition(";base64,")[2]
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def pictures(result) -> list[ImagePart]:
    return [part for part in result.output if isinstance(part, ImagePart)]


@pytest.mark.parametrize("tool", [ComputerLookTool, ComputerDoTool])
def test_place_is_asked_for_only_where_there_is_a_choice(tool):
    def properties(*places):
        return tool(lambda: places).get_parameters_schema()["properties"]

    assert "place" not in properties("linux.docker")
    assert properties("linux.docker", "android")["place"]["enum"] == [
        "",
        "linux.docker",
        "android",
    ]


def test_only_the_steps_that_the_places_can_do_are_offered():
    tool = ComputerDoTool(kinds=lambda: frozenset({"run", "click"}))
    items = tool.get_parameters_schema()["properties"]["steps"]["items"]
    assert items["properties"]["do"]["enum"] == ["click", "run"]


def test_the_step_schema_names_every_kind_and_field():
    items = ComputerDoTool().get_parameters_schema()["properties"]["steps"]["items"]
    from_kinds = {name for kind in run.KINDS.values() for name in kind.fields}
    assert set(items["properties"]) == {"do", *from_kinds}
    assert items["properties"]["do"]["enum"] == list(run.KINDS)


async def test_a_look_gives_the_picture_and_the_windows(access):
    await access.session().look()
    access.place.desktop.open_window("Krita")
    result = await call(ComputerLookTool(), access)
    assert result.success and len(pictures(result)) == 1
    assert "Screen 400x300." in told(result)
    assert "- Krita [10, 10, 100, 80]" in told(result)
    assert "Words read" not in told(result)


async def test_a_stopped_list_still_brings_its_picture(access):
    steps = [CLICK, {"do": "check", "that": {"window": "Saved"}, "timeout": 0.01}]
    result = await call(ComputerDoTool(), access, steps=[*steps, CLICK])
    assert told(result).startswith("Stopped at step 2: the check does not hold")
    assert "1 step done before it" in told(result)
    assert result.error is None and len(pictures(result)) == 1


async def test_pictures_asked_for_come_before_the_last_one(access):
    whole = await call(ComputerDoTool(), access, steps=[CLICK, {"do": "picture"}])
    assert len(pictures(whole)) == 1
    steps = [CLICK, {"do": "picture"}, CLICK]
    result = await call(ComputerDoTool(), access, steps=steps)
    assert told(result).endswith("Picture of step 2:")
    assert [part.source_name for part in pictures(result)] == ["screen 2", "screen now"]


async def test_only_what_is_new_is_shown_again(access):
    async def do(**who):
        steps = [{"do": "move", "x": 1, "y": 1}]
        return await call(ComputerDoTool(), access, steps=steps, **who)

    def sizes(result):
        return [_opened(part).size for part in pictures(result)]

    await access.session().look()
    own, desk = {"agent": object()}, access.place.desktop
    whole = [desk.image.size]
    assert sizes(await do(**own)) == whole
    same = await do(**own)
    assert pictures(same) == [] and "looks the same" in told(same)
    # a faint change, and one more: both are told against the same whole picture
    desk.paint((200, 100, 219, 109), "#f0f0f0")
    part = await do(**own)
    assert sizes(part) == [(52, 42)] and "[184, 84, 52, 42]" in told(part)
    desk.paint((230, 100, 239, 109), "black")
    part = await do(**own)
    assert "[184, 84, 72, 42]" in told(part)
    assert _opened(pictures(part)[0]).getpixel((50, 20)) == (0, 0, 0)
    # who has not seen that picture gets the whole one, and so does who asks for it
    assert sizes(await do(**own, subagent="explore")) == whole
    assert sizes(await do()) == whole
    assert sizes(await call(ComputerLookTool(), access, **own)) == whole
    assert pictures(await do(**own)) == []
    desk.paint((0, 0, 399, 200), "black")
    assert sizes(await do(**own)) == whole


async def test_a_model_without_eyes_gets_words_and_is_told_once(access):
    blind = Access(sees=False)
    await blind.session().look()
    blind.place.desktop.words = [
        Words(f"line {n}", 10, n, 20, 10) for n in range(SHOWN_WORDS + 5)
    ]
    tool = ComputerLookTool()
    first, second = await call(tool, blind), await call(tool, blind)
    assert pictures(first) == [] and "(20, 5) line 0" in told(first)
    assert "and 5 more lines" in told(first)
    assert "takes no pictures" in told(first)
    assert "takes no pictures" not in told(second)


async def test_steps_are_told_as_done_where_no_words_can_be_read():
    access = Access(sees=False)
    await access.session().look()
    access.place.desktop.wordless = "tesseract is not installed"
    said = told(await call(ComputerDoTool(), access, steps=[CLICK]))
    assert "1 step done" in said and "tesseract is not installed" in said
    said = told(await call(ComputerLookTool(), access))
    assert "Screen " in said and "tesseract is not installed" in said
    on_text = [{"do": "click", "text": "Save"}]
    said = told(await call(ComputerDoTool(), access, steps=on_text))
    assert said.startswith("Stopped at step 1: tesseract is not installed")


async def test_a_row_is_told_from_left_to_right_with_what_cannot_be_read():
    access = Access(sees=False)
    await access.session().look()
    access.place.desktop.words = [
        Words("Edit", 60, 10, 20, 10),
        Words("", 100, 10, 40, 10, unread=True),
        Words("File", 10, 11, 20, 10),
    ]
    said = told(await call(ComputerLookTool(), access))
    assert f"(20, 16) File\n(70, 15) Edit\n(120, 15) {UNREAD}" in said


@pytest.mark.parametrize(
    ("args", "says"),
    [
        ({}, "steps is required"),
        ({"steps": [{"do": "jump"}]}, "there is no 'jump'"),
        ({"steps": [CLICK], "on_new_window": "maybe"}, "must be stop or go"),
        ({"steps": [CLICK], "place": "moon"}, "there is no place 'moon'"),
        ({"step": [CLICK]}, "unknown argument 'step'"),
    ],
)
async def test_a_wrong_call_says_what_is_wrong_and_does_nothing(access, args, says):
    await access.session().look()
    result = await call(ComputerDoTool(), access, **args)
    assert says in result.error
    assert access.place.desktop.steps == []


async def test_without_a_chosen_place_the_tool_says_who_can_change_that():
    result = await call(ComputerLookTool(), None)
    assert result.error == NO_PLUGIN
