"""E2E journey: a Gems shows a person in the page where to begin and how to add a provider.

The person asks in the chat of the Gems where to begin, which frames the lessons, how to
make the text larger, which frames that part of the settings, how Studio works, which begins its
lesson, and "how do I add my own provider?". The Gems, a real one with a scripted model, looks at
what the page has and points at one control after the other. The person does what the
frame is around, against a model server of the test. In the end KT, in a process of its
own and without a script, gets an answer from that model.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import fake_model_server
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000

# What the Gem writes for each control, and what the person puts in there.
STEPS = [
    ("provider.add", "Press here to add your own provider.", None),
    ("provider.name", "Give it a short name.", "mine"),
    ("provider.address", "The address of its API, with /v1.", "{url}"),
    ("provider.save", "Save it.", None),
    ("provider.key", "Now its key.", None),
    ("provider.key-field", "Put the key in here.", "{key}"),
    ("provider.key-save", "Save the key.", None),
    ("model.new", "Add a model of it.", None),
    ("model.from", "Choose your provider here.", None),
    ("model.found", "Choose a model.", None),
    ("model.default", "Make it the usual one.", None),
]


BEGIN = [("lessons.begin", "Begin with these lessons.", None)]
LARGER = [("setting:text-size", "Make the text of each place larger here.", None)]


def _point(guide) -> str:
    steps = [{"control": name, "text": text} for name, text, _ in guide]
    return f"[/kt_point]\n@@steps={json.dumps(steps)}\n[kt_point/]"


SCRIPT = [
    {
        "match": "how does Studio work",
        "response": "[/kt_point]\n@@lesson=studio\n[kt_point/]",
    },
    {"match": "I am new here, where do I begin", "response": _point(BEGIN)},
    {"match": "the text is too small", "response": _point(LARGER)},
    {
        "match": "how do I add my own provider",
        "response": "[/kt_look]\n@@at=page\n[kt_look/]",
    },
    {"match": "The user looks at KT on a computer", "response": _point(STEPS)},
    {"match": "It is shown now", "response": "I have marked where to press."},
    {"response": "Nothing to do."},
]


def test_a_gem_shows_how_to_add_a_provider(tmp_path, browser):
    creature = tmp_path / "ruby"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: ruby\nsystem_prompt: You help.\ntool_format: bracket\n",
        encoding="utf-8",
    )
    kt = Kt(tmp_path / "home", SCRIPT)
    errors = []
    with fake_model_server() as models, kt.serve() as server:
        models.key = "key-of-the-test"
        models.models = ["small-model"]
        gem = server.post("/api/gems", {"name": "Ruby", "creature": str(creature)})
        ruby = f"/api/gems/{gem['id']}"
        wait_until_sync(
            lambda: server.get(f"{ruby}/diary")["entries"]
            and server.get(ruby)["state"] != "working",
            what="the first wake to end",
            timeout=60,
        )

        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        reports = []
        page.on(
            "websocket",
            lambda socket: "/ws/page" in socket.url
            and socket.on("framesent", reports.append),
        )
        page.goto(f"{server.url}/?open=gems")
        page.locator("[data-test=gem-talk]").click(timeout=SHOWN)
        # A Gem can only point in a page that has said where the user is.
        wait_until_sync(
            lambda: page.title() and reports,
            what="the page to say where the user is",
        )
        note = page.locator("[data-test=point-note]")
        _ask(page, "I am new here, where do I begin?")
        note.get_by_text(BEGIN[0][1], exact=True).wait_for(timeout=SHOWN)
        _is_framed(page, page.locator("[data-control='lessons.begin']:visible"))
        page.locator("[data-test=point-end]").or_(
            page.locator("[data-test=point-next]")
        ).first.click()
        note.wait_for(state="hidden", timeout=SHOWN)

        page.goto(f"{server.url}/?open=gems")
        page.locator("[data-test=gem-talk]").click(timeout=SHOWN)
        _ask(page, "the text is too small")
        note.get_by_text(LARGER[0][1], exact=True).wait_for(timeout=SHOWN)
        _is_framed(page, page.locator("[data-place='text-size']:visible"))
        page.locator("[data-test=point-next]").click()
        note.wait_for(state="hidden", timeout=SHOWN)

        page.goto(f"{server.url}/?open=gems")
        page.locator("[data-test=gem-talk]").click(timeout=SHOWN)
        _ask(page, "how does Studio work?")
        note.get_by_text("Say in one sentence").wait_for(timeout=SHOWN)
        _is_framed(page, page.locator("[data-control='studio.sentence']:visible"))
        page.keyboard.press("Escape")
        note.wait_for(state="hidden", timeout=SHOWN)
        assert "studio" in server.get("/api/lessons")["seen"]

        page.goto(f"{server.url}/?open=gems")
        page.locator("[data-test=gem-talk]").click(timeout=SHOWN)
        _ask(page, "how do I add my own provider?")
        note.wait_for(timeout=SHOWN)
        words = next(json.loads(r)["words"] for r in reports if '"words"' in r)
        for name, text, value in STEPS:
            note.get_by_text(text, exact=True).wait_for(timeout=SHOWN)
            control = page.locator(
                f"[data-control='{name}']:visible, [data-control-as='{name}']:visible"
            ).first
            _is_framed(page, control)
            if name != "model.found":
                stands = [control.inner_text(), control.get_attribute("placeholder")]
                assert any(w in str(stands) for w in words[name].split(" / ")), name
            if value is not None:
                field = control.locator("input").or_(
                    control.and_(page.locator("input"))
                )
                field.first.fill(value.format(url=models.base_url, key=models.key))
                field.first.blur()
            elif name == "model.from":
                control.locator(".el-select").click()
                page.get_by_role("option", name="mine", exact=True).click()
                page.locator("[data-test=point-next]").click()
            elif name == "model.found":
                control.get_by_role("button", name="small-model").click()
            else:
                control.click()
        note.wait_for(state="hidden", timeout=SHOWN)

        wait_until_sync(
            lambda: "mine/"
            in server.get("/api/settings/default-model")["default_model"],
            what="the new model to be the default one",
        )
        del kt.env["KT_TEST_LLM_SCRIPT"]
        said = kt.run("doctor", "--ping").stdout
        assert "llm ping" in said and [c["model"] for c in models.chats] == [
            "small-model"
        ], said
    assert errors == []


def _ask(page, question) -> None:
    page.locator("textarea:visible").last.fill(question)
    page.get_by_role("button", name="Send message", exact=True).click()


def _is_framed(page, control) -> None:
    """The frame of the guide is around the control that the step is about, in view."""

    def framed() -> bool:
        frame = page.locator("[data-test=point-frame]").bounding_box()
        box = control.bounding_box()
        if not frame or not box:
            return False
        low = frame["y"] + frame["height"]
        beside = frame["x"] + frame["width"] / 2 - box["x"] - box["width"] / 2
        return abs(beside) < 24 and 0 <= frame["y"] <= box["y"] + 1 and low <= 860

    wait_until_sync(framed, what="the frame to be around the control", timeout=20)
