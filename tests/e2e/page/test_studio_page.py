"""E2E journey: a person changes a creature of an installed package in their own copy.

They open the package in Studio, start to change its creature, read there that an update
keeps their changes, and take a copy. What they had typed is in the copy, which
they save and can choose for a new session. They copy a tool of it too, and on a phone,
in the files of the Library, the creature once more. The package stays as installed.

Another one makes a creature with a tool of its own in the page, gives it one that is there
too, tries the tool until it answers, runs the creature, and takes both to a second computer
as a package.

A third says in a sentence what they want. The keeper names and builds the creature, and
they take back one part of what it changed; the rest of the change stays. What its files
name and KT does not have is told over the trial, and handed to the keeper. The creature
before that and the one after answer the same question side by side, and one is kept. A
config that nobody can read is handed to the keeper as well. On a tablet and on a phone they
open it with a finger, for which every button is large enough. A new name leaves the page
that is open as it is.

A fourth asks the keeper for somebody else beside the creature. The page shows the team, one
of it is opened and changed, on a phone too. When that one leaves, it is one creature again.

A fifth deletes: a creature from its card, and brings it back at once; the same one on its page,
and brings it back from the list later; a team in the rail. What was built on the creature says
what it lacks meanwhile.

Somebody new is asked in Studio whether they want to be led through it, and is: on a computer
and on a phone every step frames what is there, from the sentence to the button that starts a conversation.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import shutil

import pytest

from tests.e2e._kt import KNOWS_KT, Kt
from tests.helpers.waiting import not_in_use, wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
TABLET = {
    "viewport": {"width": 1180, "height": 820},
    "has_touch": True,
    "is_mobile": True,
}
# The buttons of Studio and its rail that a finger cannot hit 21 px from their middle.
# A stage comes in with a movement, which ends first.
TOO_SMALL = """async () => {
    const ends = (one) => one.effect.getComputedTiming().endTime !== Infinity
    const moving = document.getAnimations().filter(ends)
    await Promise.allSettled(moving.map((one) => one.finished))
    const own = "[data-test=studio-app] button, [data-test=studio-rail] button"
    const small = []
    for (const button of document.querySelectorAll(own)) {
        if (button.closest(".kt-v2-transcript")) continue
        const { x, y, width, height } = button.getBoundingClientRect()
        const middle = [x + width / 2, y + height / 2]
        const hits = (dx, dy) =>
            button.contains(document.elementFromPoint(middle[0] + dx, middle[1] + dy))
        if (!hits(0, 0) || middle[1] < 130 || middle[1] > innerHeight - 90) continue
        if (![[-21, 0], [21, 0], [0, -21], [0, 21]].every((way) => hits(...way)))
            small.push(button.dataset.test || button.title || button.innerText)
    }
    return small
}"""
# How far the only icon of a button above the trial is from the middle of it, by its name.
OFF_THE_MIDDLE = """() => Object.fromEntries(
    [...document.querySelectorAll("[data-test=raise-tools-trial] button")]
        .filter((button) => button.offsetParent && !button.innerText.trim())
        .map((button) => {
            const icon = button.querySelector("[class*=i-carbon]").getBoundingClientRect()
            const own = button.getBoundingClientRect()
            const off = icon.x + icon.width / 2 - own.x - own.width / 2
            return [button.dataset.test, Math.round(off)]
        }))"""
LAYERS = """() => [...document.querySelectorAll(".st-text")].map((text) =>
    ["div", "textarea"].map((layer) => {
        const { fontSize, lineHeight, letterSpacing } = getComputedStyle(text.querySelector(layer))
        return [fontSize, lineHeight, letterSpacing].join()
    })
)"""
LISTS = (
    "- Green\n  - Sencha\n    - Asatsuyu\n\n1. Boil\n\nLater:\n\n99. Pour\n100. Drink"
)
# What stands before each item of a list, and whether there is room for it.
SIGNS = """() => [...document.querySelectorAll("[data-test=raise-build] .md-content li")].map((item) => {
    const list = item.parentElement
    const pen = document.createElement("canvas").getContext("2d")
    pen.font = getComputedStyle(item).font
    const number = list.tagName === "OL" ? list.start + [...list.children].indexOf(item) + "." : ""
    const fits = pen.measureText(number).width < parseFloat(getComputedStyle(list).paddingLeft)
    return [getComputedStyle(item).listStyleType, fits]
})"""
TOOL = 'class Knock:\n    """Knocks."""\n'
CONFIG = "name: helper\ndescription: Helps the crew.\nsystem_prompt: You help.\n"


def _read(file):
    """What ``file`` holds; nothing while Windows has it closed for being replaced."""
    try:
        return file.read_text("utf-8")
    except PermissionError:
        return ""


def _write_line(page, old: str, new: str) -> None:
    """Write ``new`` in place of the line of the code editor that has ``old``."""
    editor = page.locator(".monaco-editor:visible").first
    line = editor.locator(".view-line", has_text=old)
    # The editor draws only the lines that are in view, and wraps by the width of the font.
    editor.hover()
    while not line.count():
        page.mouse.wheel(0, 200)
        page.wait_for_timeout(50)
    line.click(timeout=SHOWN)
    page.keyboard.press("ControlOrMeta+L")
    # The editor begins the line after it by itself.
    page.keyboard.insert_text(f"{new}\n")


def test_a_creature_of_a_package_is_changed_in_a_copy(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Nothing to do."}])
    package = tmp_path / "home" / "kt" / "packages" / "crew"
    helper = package / "creatures" / "helper"
    helper.mkdir(parents=True)
    (package / "kohaku.yaml").write_text("name: crew\nversion: 1.0.0\n", "utf-8")
    (package / ".kt_install_info.json").write_text(
        json.dumps({"source": "https://example.invalid/crew", "spec": "@crew"}), "utf-8"
    )
    (helper / "config.yaml").write_text(CONFIG, "utf-8")
    tool = package / "modules" / "tools" / "knock.py"
    tool.parent.mkdir(parents=True)
    tool.write_text(TOOL, "utf-8")
    (tool.parent / "ring.py").write_text("from .knock import Knock\n", "utf-8")
    project = tmp_path / "home" / "kt" / "project"
    errors = []
    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=studio")
        page.locator("[data-test=studio-ws-switch]").click(timeout=SHOWN)
        page.locator("[data-test=studio-ws-pkg-crew]").click()
        page.get_by_text("helper", exact=True).first.click(timeout=SHOWN)
        note = page.locator("[data-test=package-note]")
        note.get_by_text("An update keeps your changes").wait_for(timeout=SHOWN)

        # In a narrow window the talk and the design take turns.
        page.set_viewport_size({"width": 768, "height": 860})
        page.locator("[data-test=raise-tab-build]").click(timeout=SHOWN)
        note.wait_for(state="hidden", timeout=SHOWN)
        page.locator("[data-test=raise-tab-design]").click(timeout=SHOWN)
        note.wait_for(timeout=SHOWN)
        page.set_viewport_size({"width": 1280, "height": 860})

        def says(what: str) -> None:
            """Write what it is for; the page keeps it by itself."""
            page.locator("[data-test=design-about]").click(timeout=SHOWN)
            page.locator("[data-test=design-about-text]").fill(what)
            page.keyboard.press("Enter")

        about = page.locator("[data-test=design-about]")
        assert about.inner_text() == "Helps the crew."

        # What is typed while the copy is made is in the copy.
        held = []
        page.route("**/creatures/helper/copy", held.append)
        page.locator("[data-test=creature-copy]").click()
        while not held:
            page.wait_for_timeout(20)
        made = held[0].fetch()
        says("Helps me.")
        held[0].fulfill(response=made)
        note.wait_for(state="hidden", timeout=SHOWN)

        mine = project / "creatures" / "helper"
        wait_until_sync(
            lambda: "Helps me." in _read(mine / "config.yaml"),
            what="the saved copy",
            timeout=SHOWN / 1000,
        )
        assert "Helps the crew." in _read(helper / "config.yaml")

        # A save the disk refuses is said, and nothing typed is lost.
        config, kept = mine / "config.yaml", mine / "kept"
        wait_until_sync(not_in_use(lambda: config.rename(kept)), what="the file")
        config.mkdir()
        says("Helps us all.")
        refused = page.get_by_text("Not saved, your changes are still here")
        refused.wait_for(timeout=SHOWN)
        assert about.inner_text() == "Helps us all."
        config.rmdir()
        kept.rename(config)
        page.keyboard.press("ControlOrMeta+S")
        refused.wait_for(state="hidden", timeout=SHOWN)
        wait_until_sync(
            lambda: "Helps us all." in _read(config),
            what="the second save",
            timeout=SHOWN / 1000,
        )

        # It gets a look to start with, and is one at random again without.
        for look, line in (("onyx", True), ("random", False)):
            page.locator("[data-test=creature-look]").click()
            page.locator(f"[data-test=look-choice-{look}]").click(timeout=SHOWN)
            wait_until_sync(
                lambda line=line: ("look: onyx" in _read(config)) == line,
                what=f"the look {look}",
                timeout=SHOWN / 1000,
            )

        page.goto(f"{server.url}/?open=history")
        page.locator("[data-test=rail-new-session]").click(timeout=SHOWN)
        own = page.locator("[data-test=add-config-helper]").filter(
            has_text="@/creatures/helper"
        )
        own.get_by_text("Helps us all.").click(timeout=SHOWN)

        page.goto(f"{server.url}/?open=studio")
        page.locator("[data-test=studio-ws-switch]").click(timeout=SHOWN)
        page.locator("[data-test=studio-ws-pkg-crew]").click()
        page.get_by_text("ring", exact=True).first.click(timeout=SHOWN)
        note.get_by_text("A copy of this file alone does not work").wait_for(
            timeout=SHOWN
        )
        page.get_by_text("knock", exact=True).first.click(timeout=SHOWN)
        note.get_by_text("alone does not work").wait_for(state="hidden", timeout=SHOWN)
        page.locator("[data-test=module-copy]").click(timeout=SHOWN)
        note.wait_for(state="hidden", timeout=SHOWN)
        wait_until_sync(
            lambda: _read(project / "modules/tools/knock.py") == TOOL,
            what="the copied tool",
            timeout=SHOWN / 1000,
        )

        phone = browser.new_context(**PHONE, is_mobile=True, locale="en-US").new_page()
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.goto(f"{server.url}/?open=library/installed")
        phone.locator("[data-test=edit-files]").click(timeout=SHOWN)
        phone.get_by_text("creatures/helper/config.yaml").click(timeout=SHOWN)
        text = phone.locator("textarea:visible")
        phone.wait_for_function(
            "() => [...document.querySelectorAll('textarea')]"
            ".some((area) => area.value.includes('Helps the crew.'))"
        )
        text.fill(CONFIG.replace("the crew", "on the way"))
        phone.locator("[data-test=part-copy]").click()
        phone.get_by_text("creatures/helper-2/config.yaml").last.wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: "on the way" in text.input_value(),
            what="the typed text in the copy",
            timeout=SHOWN / 1000,
        )
        phone.get_by_role("button", name="Save", exact=True).click()
        phone.get_by_text("Saved creatures/helper-2").wait_for(timeout=SHOWN)
        third = project / "creatures" / "helper-2" / "config.yaml"
        assert "on the way" in third.read_text("utf-8")

        assert (helper / "config.yaml").read_text("utf-8") == CONFIG
        assert tool.read_text("utf-8") == TOOL
        assert not errors


def test_an_own_creature_goes_to_another_computer(tmp_path, browser):
    wanted = {"response": "", "calls": [["reserve", {"text": "three ferns"}]]}
    kt = Kt(tmp_path / "home", [wanted, {"response": "Reserved."}])
    errors = []
    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=studio")

        def click(name: str) -> None:
            page.locator(f"[data-test={name}]").first.click(timeout=SHOWN)

        click("studio-starter-blank")
        click("raise-name")
        page.locator("[data-test=inline-name-input]").fill("店員", timeout=SHOWN)
        page.keyboard.press("Enter")

        # From the creature: what is there is one press, a new tool a name and a sentence.
        renamed = page.locator("[data-test=studio-rail-creature-店員][aria-current]")
        renamed.wait_for(timeout=SHOWN)
        click("design-add-tools")
        click("design-put-grep")
        page.locator("[data-test=design-part-grep]").wait_for(timeout=SHOWN)
        click("design-write-own")
        page.locator("[data-test=design-own-name]").fill("reserve")
        page.locator("[data-test=design-own-about]").fill("Reserves plants.")
        click("design-own-make")

        # A mistake is shown with its line, and the tool answers once it is repaired.
        page.locator("[data-test=trial-text]").fill("three ferns", timeout=SHOWN)
        code = page.locator(".monaco-editor:visible").first
        code.get_by_text("ToolResult").first.wait_for(timeout=SHOWN)
        own = tmp_path / "home" / "kt" / "project" / "creatures" / "店員" / "tools"

        def answer_with(value: str) -> None:
            _write_line(page, "ToolResult(", f"        return ToolResult({value})")
            click("design-code-save")
            wait_until_sync(
                lambda: value in _read(own / "reserve.py"),
                what="the changed tool",
                timeout=SHOWN / 1000,
            )
            click("trial-run")

        answer_with('output=wanted + args["text"]')
        shown = page.locator("[data-test=trial-line]", has_text="wanted + args")
        shown.wait_for(timeout=SHOWN)
        answer_with('output="Kept: " + args["text"]')
        answer = page.locator("[data-test=trial-output]", has_text="Kept: three ferns")
        answer.wait_for(timeout=SHOWN)

        # The creature runs, and from its session one is back at the creature.
        click("creature-back")
        click("creature-run")
        page.locator("[data-test=new-pwd-input]").fill(str(kt.work), timeout=SHOWN)
        click("new-submit")
        page.locator("[data-test=v2-tab-chat]").wait_for(timeout=SHOWN)
        page.locator("textarea:visible").last.fill("Three ferns.", timeout=SHOWN)
        page.keyboard.press("Enter")
        page.get_by_role("button", name="Allow once", exact=True).click(timeout=SHOWN)
        page.get_by_text("Reserved.", exact=True).first.wait_for(timeout=SHOWN)
        click("open-in-studio")
        page.locator("[data-test=design-part-reserve]").wait_for(timeout=SHOWN)

        click("creature-back")
        click("studio-make-package")
        page.locator("[data-test=package-name]").fill("plant-shop")
        page.locator("[data-test=package-folder-input]").fill(str(kt.work))
        click("package-submit")
        click("package-open")
        page.locator("[data-test=studio-ws-switch]", has_text="plant-shop").wait_for(
            timeout=SHOWN
        )
        page.locator("[data-test=studio-creature-店員]").wait_for(timeout=SHOWN)
        assert not errors

    other = Kt(tmp_path / "other", [wanted, {"response": "Reserved."}])
    shutil.copytree(kt.work / "plant-shop", other.work / "plant-shop")
    installed = other.run("install", "./plant-shop")
    assert installed.returncode == 0, installed.stdout + installed.stderr
    done = other.run("run", "@plant-shop/creatures/店員", "--task", "Three ferns.")
    assert done.returncode == 0 and "Reserved." in done.stdout, (
        done.stdout + done.stderr
    )


def test_a_creature_is_raised_from_a_sentence(tmp_path, browser):
    folder = "creatures/tea-friend"
    about = "description: Says how long a tea brews.\n"
    first = f"name: tea-friend\n{about}system_prompt: You know tea.\ntools: [read]\n"
    second = first.replace("brews.", "brews, and keeps a list.").replace(
        "[read]", "[read, write]"
    )

    def writes(config: str) -> list[dict]:
        path = f"{folder}/config.yaml"
        return [
            {"response": "", "calls": [["read", {"path": path}]]},
            {
                "response": "",
                "calls": [["write", {"path": path, "content": config}]],
            },
        ]

    named = {"name": "tea-friend", "description": "Knows tea."}
    script = [{"response": "", "calls": [["name_creature", named]]}, *writes(first)]
    asks = [["ask", {"question": "Green or black?", "wait": True}]]
    script += [
        {"response": f"It knows tea now.\n\n{LISTS}"},
        {"response": "", "calls": asks},
        *writes(second),
    ]
    kt = Kt(tmp_path / "home", [*script, {"response": "It keeps a list now."}])
    config = tmp_path / "home" / "kt" / "project" / folder / "config.yaml"
    errors = []
    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))

        def answered(text: str) -> None:
            """Wait for the answer, and allow what the keeper asks for until then."""

            def there() -> bool:
                asked = page.get_by_role("button", name="Allow once", exact=True)
                if asked.count():
                    asked.first.click()
                return page.get_by_text(text, exact=True).count() > 0

            wait_until_sync(there, what=text, timeout=SHOWN / 1000)

        page.goto(f"{server.url}/?open=studio")
        page.locator("[data-test=studio-sentence-text]").fill(
            "Something that helps me with tea", timeout=SHOWN
        )
        page.keyboard.press("Enter")
        answered("It knows tea now.")
        page.locator("[data-test=raise-name]", has_text="tea-friend").wait_for(
            timeout=SHOWN
        )

        signs = ["disc", "circle", "square", "decimal", "decimal", "decimal"]
        assert page.evaluate(SIGNS) == [[sign, True] for sign in signs]

        page.locator("[data-test=raise-build] textarea:visible").last.fill(
            "Let it keep a list."
        )
        page.keyboard.press("Enter")

        # What the keeper asks is on the screen here; everywhere else it is counted.
        count = page.locator("[data-test=rail-waiting-count]")
        words = page.locator("[data-test=question-words]:visible")
        words.wait_for(timeout=SHOWN)
        open_now = server.get("/api/sessions/open")
        assert [row["to_decide"] for row in open_now] == [1]
        # It goes by the creature that is being made, not by who makes it.
        assert open_now[0]["called"] == {"keeper": "tea-friend"}
        assert open_now[0]["title"] == "tea-friend"
        assert count.count() == 0
        page.locator("[data-test=creature-back]").click()
        count.wait_for(timeout=SHOWN)
        # The list keeps saying so, with the page of the creature closed.
        page.wait_for_timeout(3000)
        assert count.inner_text() == "1"
        page.locator("[data-test=rail-nav-waiting]").click()
        words.fill("Green", timeout=SHOWN)
        assert count.count() == 0
        page.locator("[data-test=question-send]:visible").click()
        answered("It keeps a list now.")
        who = page.locator("[data-test=design-who] [data-test=design-take-back]")
        made = page.locator("[data-test=design-made] [data-test=design-take-back]")
        who.wait_for(timeout=SHOWN)
        # The page looks for changed files every two seconds.
        page.locator("[data-test=design-part-write]").wait_for(timeout=SHOWN)

        # The marks are there after a reload too.
        page.reload()
        made.click(timeout=SHOWN)
        made.wait_for(state="hidden", timeout=SHOWN)
        assert who.is_visible()
        wait_until_sync(
            lambda: (said := _read(config)) and "write" not in said,
            what="the file without what was taken back",
            timeout=SHOWN / 1000,
        )
        assert "keeps a list" in _read(config)

        # What its files name and KT does not have is told over the trial.
        config.write_text(first.replace("[read]", "[read, no_such_tool]"), "utf-8")
        answers = tmp_path / "home" / "script.json"
        answers.write_text(json.dumps({"script": ["Three minutes."]}), "utf-8")
        page.locator("[data-test=raise-side-try]").click(timeout=SHOWN)
        page.locator("[data-test=raise-talk-trial] textarea:visible").last.fill(
            "How long?", timeout=SHOWN
        )
        page.keyboard.press("Enter")
        page.locator("[data-test=raise-mend-notes]").click(timeout=SHOWN)
        page.locator("[data-test=raise-talk-keeper]", has_text="no_such_tool").wait_for(
            timeout=SHOWN
        )

        # The one before the slip answers the same question beside it, and is kept; not
        # while the keeper is at it.
        raised = "/api/studio/raise/creatures/tea-friend"
        page.locator("[data-test=raise-talk-keeper]").get_by_text(
            "It keeps a list now."
        ).nth(1).wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: not server.get(raised)["keeper"]["busy"],
            what="the keeper to rest",
            timeout=SHOWN / 1000,
        )
        page.locator("[data-test=design-past]").click()
        page.locator("[data-test^=design-compare-]:enabled").first.click(timeout=SHOWN)
        page.locator("[data-test=raise-compare-said]", has_text="How long?").click(
            timeout=SHOWN
        )
        for place in ("left", "right"):
            side = page.locator(f"[data-test=raise-compare-answers-{place}]")
            side.get_by_text("Three minutes.").wait_for(timeout=SHOWN)
        page.locator("[data-test=raise-compare-keep-left]:enabled").click(timeout=SHOWN)
        page.locator("[data-test=raise-compare]").wait_for(
            state="hidden", timeout=SHOWN
        )
        wait_until_sync(
            lambda: "no_such_tool" not in _read(config),
            what="the creature as it was before",
            timeout=SHOWN / 1000,
        )
        assert "keeps a list" in _read(config)

        # One without a name goes by what the user wished for.
        raised = "/api/studio/raise/creatures"
        made = server.post(raised, {"wish": "Sings to me\nevery day"})["name"]
        server.post(f"{raised}/{made}/open", {"kind": "keeper"})
        wait_until_sync(
            lambda: "Sings to me"
            in [row["title"] for row in server.get("/api/sessions/open")],
            what="the title from the wish",
            timeout=SHOWN / 1000,
        )
        server.post(f"{raised}/{made}/name", {"name": "singer"})
        titles = [row["title"] for row in server.get("/api/sessions/open")]
        assert "singer" in titles and "Sings to me" not in titles

        # On a tablet Studio is in the bar, and every button is large enough for a finger.
        tablet = browser.new_page(**TABLET, locale="en-US")
        tablet.on("pageerror", lambda error: errors.append(str(error)))
        tablet.goto(server.url)
        tablet.locator("[data-test=touch-nav-studio]").tap(timeout=SHOWN)
        sentence = tablet.locator("[data-test=studio-raise]")
        sentence.wait_for(timeout=SHOWN)
        assert tablet.evaluate(TOO_SMALL) == []
        tablet.locator("[data-test=studio-rail-creature-tea-friend]").tap()
        reads = tablet.locator("[data-test=design-part-read]")
        reads.wait_for(timeout=SHOWN)
        assert tablet.evaluate(TOO_SMALL) == []
        # What marks new words lies under a field, line for line.
        layers = tablet.evaluate(LAYERS)
        assert layers and all(marks == field for marks, field in layers), layers
        reads.tap()
        tablet.locator("[data-test=design-tool-once]").wait_for(timeout=SHOWN)
        assert tablet.evaluate(TOO_SMALL) == []
        tablet.locator("[data-test=creature-back]").tap()
        tablet.locator("[data-test=design-past]").tap(timeout=SHOWN)
        tablet.locator("[data-test^=design-compare-]:enabled").first.tap(timeout=SHOWN)
        tablet.locator("[data-test=raise-compare-keep-right]:enabled").wait_for(
            timeout=SHOWN
        )
        assert tablet.evaluate(TOO_SMALL) == []
        tablet.locator("[data-test=raise-compare-leave]").tap()
        reads.wait_for(timeout=SHOWN)
        tablet.go_back()
        sentence.wait_for(timeout=SHOWN)
        tablet.go_back()
        tablet.locator("[data-test=studio-app]").wait_for(state="detached")

        # On a phone the design, the keeper and the trial are three tabs, and a config that
        # nobody can read goes from the one to the other.
        good = _read(config)
        config.write_text("name: [", "utf-8")
        phone = browser.new_context(**PHONE, is_mobile=True, locale="en-US").new_page()
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.goto(server.url)
        phone.locator("[data-test=touch-nav-studio]").tap(timeout=SHOWN)
        phone.locator("[data-test=studio-creature-tea-friend]").tap(timeout=SHOWN)
        phone.locator("[data-test=raise-tab-design]").tap(timeout=SHOWN)
        phone.locator("[data-test=parts-mend]").tap(timeout=SHOWN)
        phone.locator("[data-test=raise-talk-keeper]:visible").wait_for(timeout=SHOWN)
        config.write_text(good, "utf-8")
        phone.locator("[data-test=raise-tab-design]").tap()
        phone.locator("[data-test=design-part-read]").wait_for(timeout=SHOWN)
        assert phone.evaluate(TOO_SMALL) == []

        # Whoever looks at a part stays there while the creature gets another name.
        phone.locator("[data-test=design-part-read]").tap()
        once = phone.locator("[data-test=design-tool-once]").element_handle(
            timeout=SHOWN
        )
        phone.locator("[data-test=design-tool-once] [data-test=tool-trial]").wait_for(
            timeout=SHOWN
        )
        with phone.expect_response("**/creatures/tea-timer", timeout=SHOWN):
            server.post(f"{raised}/tea-friend/name", {"name": "tea-timer"})
        phone.wait_for_function(
            "() => JSON.parse(localStorage['kt.studio.route']).name === 'tea-timer'"
        )
        assert once.is_visible()
        phone.locator("[data-test=creature-back]").tap()
        phone.locator("[data-test=raise-name]", has_text="tea-timer").wait_for(
            timeout=SHOWN
        )
        assert phone.locator("[data-test=design-part-read]").is_visible()

        # The trial goes on there, and is started over with a button that shows its icon in
        # the middle.
        phone.locator("[data-test=raise-tab-try]").tap()
        trial = phone.locator("[data-test=raise-talk-trial]")
        trial.get_by_text("How long?").first.wait_for(timeout=SHOWN)
        off = phone.evaluate(OFF_THE_MIDDLE)
        assert off == {"raise-folder": 0, "raise-over": 0}
        trial.locator("[data-test=raise-over]").tap()
        trial.locator("[data-test=say-box]").wait_for(timeout=SHOWN)
        assert not server.get(f"{raised}/tea-timer")["trial"]["exists"]
        assert not errors


def test_a_creature_grows_into_a_team(tmp_path, browser):
    prompt = "creatures/orders/prompts/system.md"
    script = [
        {"response": "", "calls": [["add_creature", {"name": "orders"}]]},
        {"response": "", "calls": [["read", {"path": prompt}]]},
        {
            "response": "",
            "calls": [["write", {"path": prompt, "content": "You count orders.\n"}]],
        },
        {"response": "There are two now."},
    ]
    kt = Kt(tmp_path / "home", script)
    project = tmp_path / "home" / "kt" / "project"
    one = project / "creatures" / "helper"
    one.mkdir(parents=True)
    (one / "config.yaml").write_text(CONFIG, encoding="utf-8")
    recipe = project / "terrariums" / "helper" / "terrarium.yaml"
    errors = []
    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=studio")
        page.locator("[data-test=studio-creature-helper]").click(timeout=SHOWN)
        page.locator("[data-test=raise-build] textarea:visible").last.fill(
            "Somebody for the orders too", timeout=SHOWN
        )
        page.keyboard.press("Enter")
        page.locator("[data-test=design-node-orders]").wait_for(timeout=SHOWN)
        # The conversation in which it was asked for goes on there.
        page.get_by_text("There are two now.", exact=True).wait_for(timeout=SHOWN)
        page.get_by_text("Somebody for the orders too").first.wait_for(timeout=SHOWN)

        page.locator("[data-test=design-node-orders]").click()
        page.locator("[data-test=design-who-text]").click(timeout=SHOWN)
        page.keyboard.press("ControlOrMeta+End")
        page.keyboard.type("You are polite.")
        page.locator("[data-test=design-who] h3").click()
        wait_until_sync(
            lambda: "You are polite." in _read(project / prompt),
            what="the prompt of the second one",
            timeout=SHOWN / 1000,
        )

        phone = browser.new_context(**PHONE, is_mobile=True, locale="en-US").new_page()
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.goto(server.url)
        phone.locator("[data-test=touch-nav-studio]").tap(timeout=SHOWN)
        phone.locator("[data-test=studio-terrarium-helper]").tap(timeout=SHOWN)
        phone.locator("[data-test=design-member-orders]").tap(timeout=SHOWN)
        phone.get_by_text("You are polite.").wait_for(timeout=SHOWN)
        assert phone.evaluate(TOO_SMALL) == []
        phone.context.close()

        page.locator("[data-test=raise-team-back]").click()
        page.locator("[data-test=design-member-orders]").click(timeout=SHOWN)
        page.locator("[data-test=design-member-leave]").click(timeout=SHOWN)
        # The one that is left is a creature by itself again, and is the one that is open.
        page.locator(
            "[data-test=design-jar], [data-test=raise-team-back]"
        ).first.wait_for(state="detached", timeout=SHOWN)
        page.locator("[data-test=raise-name]", has_text="helper").wait_for(
            timeout=SHOWN
        )
        assert not recipe.exists()
        assert _read(one / "config.yaml") == CONFIG
        assert "You are polite." in _read(project / prompt)
        assert not errors


def test_what_is_deleted_can_come_back(tmp_path, browser):
    kt = Kt(tmp_path / "home", [])
    project = tmp_path / "home" / "kt" / "project"
    team = "terrarium:\n  name: crew\n  creatures:\n    - {name: one, base_config: ../../creatures/clerk}\n"
    files = {
        "kohaku.yaml": "name: project\n",
        "creatures/clerk/config.yaml": "name: clerk\nsystem_prompt: You sell.\n",
        "creatures/clerk/mine.txt": "a note of mine",
        "creatures/twin/config.yaml": "name: twin\nbase_config: ../clerk\n",
        "terrariums/crew/terrarium.yaml": team,
    }
    for name, text in files.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text, "utf-8")
    clerk = project / "creatures" / "clerk"
    errors = []
    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))

        def at(name: str):
            return page.locator(f"[data-test={name}]")

        def delete() -> None:
            page.get_by_role("menuitem", name="Delete", exact=True).click(timeout=SHOWN)

        page.goto(f"{server.url}/?open=studio")
        twin = at("studio-creature-twin")
        twin.wait_for(timeout=SHOWN)
        # It is there for who does not hover.
        more = at("studio-more-clerk")
        assert more.evaluate("one => getComputedStyle(one).opacity") == "1"
        more.click()
        delete()
        at("studio-creature-clerk").wait_for(state="hidden", timeout=SHOWN)
        assert not clerk.exists()
        for card in (twin, at("studio-terrarium-crew")):
            card.get_by_text("Missing: clerk").wait_for(timeout=SHOWN)
        page.get_by_text("twin, crew used it").wait_for(timeout=SHOWN)
        page.get_by_role("button", name="Restore", exact=True).first.click()
        at("studio-creature-clerk").click(timeout=SHOWN)
        assert (clerk / "mine.txt").read_text("utf-8") == "a note of mine"
        page.get_by_text("Missing:").wait_for(state="hidden", timeout=SHOWN)

        # On its own page, with what was typed a moment ago.
        at("design-about").click(timeout=SHOWN)
        at("design-about-text").fill("Sells tea.")
        page.keyboard.press("Enter")
        at("creature-more").click()
        delete()
        at("studio-overview").wait_for(timeout=SHOWN)
        wait_until_sync(lambda: not clerk.exists(), what="the folder", timeout=20)

        page.reload()
        at("studio-deleted-open").click(timeout=SHOWN)
        at("studio-deleted-clerk").locator("[data-test=studio-restore]").click()
        at("studio-creature-clerk").get_by_text("Sells tea.").wait_for(timeout=SHOWN)
        at("studio-deleted").wait_for(state="hidden", timeout=SHOWN)

        # The same menu copies and renames, and the page follows the new name.
        at("studio-creature-twin").click(button="right")
        page.get_by_role("menuitem", name="Copy", exact=True).click(timeout=SHOWN)
        page.locator("[data-test=raise-name]", has_text="twin-2").wait_for(
            timeout=SHOWN
        )
        at("creature-more").click()
        page.get_by_role("menuitem", name="Rename").click(timeout=SHOWN)
        page.locator(".el-message-box input").fill("triplet")
        page.keyboard.press("Enter")
        page.locator("[data-test=raise-name]", has_text="triplet").wait_for(
            timeout=SHOWN
        )
        at("creature-back").click()

        at("studio-rail-terrarium-crew").click(button="right")
        delete()
        at("studio-rail-terrarium-crew").wait_for(state="hidden", timeout=SHOWN)
        assert not (project / "terrariums" / "crew").exists()

        tablet = browser.new_context(**TABLET, locale="en-US").new_page()
        tablet.on("pageerror", lambda error: errors.append(str(error)))
        tablet.goto(f"{server.url}/?open=studio")
        tablet.locator("[data-test=studio-more-clerk]").wait_for(timeout=SHOWN)
        assert tablet.evaluate(TOO_SMALL) == []
        assert not errors


def test_of_five_creatures_two_go_by_a_right_click(tmp_path, browser):
    """Four of them are a team; the one that no team uses goes first, then one of the four."""
    kt = Kt(tmp_path / "home", [])
    project = tmp_path / "home" / "kt" / "project"
    four = ["buyer", "clerk", "cook", "driver"]
    for name in (*four, "spare"):
        folder = project / "creatures" / name
        folder.mkdir(parents=True)
        (folder / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You are the {name}.\n", "utf-8"
        )
    recipe = project / "terrariums" / "shop" / "terrarium.yaml"
    recipe.parent.mkdir(parents=True)
    rows = [f"    - {{name: {n}, base_config: ../../creatures/{n}}}" for n in four]
    head = ["terrarium:", "  name: shop", "  creatures:"]
    recipe.write_text("\n".join([*head, *rows, ""]), "utf-8")
    written = recipe.read_bytes()
    left = project / "creatures"
    errors = []
    with kt.serve() as server:
        # The team works, and the spare one was stopped, which leaves it in Studio.
        works = {"config_path": str(recipe.parent), "pwd": str(kt.work)}
        team = server.post("/api/sessions/active/terrarium", works)
        alone = {"config_path": str(left / "spare"), "pwd": str(kt.work)}
        stopped = server.post("/api/sessions/active/creature", alone)["session_id"]
        server.http.delete(f"/api/sessions/active/{stopped}").raise_for_status()

        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))

        def at(name: str):
            return page.locator(f"[data-test={name}]")

        def delete(row: str, name: str) -> None:
            at(f"{row}-{name}").click(button="right", timeout=SHOWN)
            page.get_by_role("menuitem", name="Delete", exact=True).click(timeout=SHOWN)
            for place in ("studio-creature", "studio-rail-creature"):
                at(f"{place}-{name}").wait_for(state="hidden", timeout=SHOWN)
            assert not (left / name).exists()

        page.goto(f"{server.url}/?open=studio")
        delete("studio-creature", "spare")
        page.get_by_text('"spare" is deleted').wait_for(timeout=SHOWN)
        assert page.get_by_text("used it").count() == 0
        assert at("studio-terrarium-shop").get_by_text("Missing:").count() == 0

        delete("studio-rail-creature", "cook")
        page.get_by_text("shop used it").wait_for(timeout=SHOWN)
        card = at("studio-terrarium-shop")
        card.get_by_text("Missing: cook").wait_for(timeout=SHOWN)
        # The team that works is whole, and its file is as it was written.
        running = server.get(f"/api/sessions/active/{team['session_id']}")
        assert sorted(one["name"] for one in running["creatures"]) == four
        assert recipe.read_bytes() == written
        # Opened, it still shows the three that are there.
        card.click()
        at("raise").wait_for(timeout=SHOWN)
        page.get_by_text("driver").first.wait_for(timeout=SHOWN)
        at("creature-back").click()

        at("studio-deleted-open").click(timeout=SHOWN)
        at("studio-deleted-cook").locator("[data-test=studio-restore]").click()
        card.get_by_text("Missing:").wait_for(state="hidden", timeout=SHOWN)
        assert sorted(one.name for one in left.iterdir()) == four
        assert at("studio-deleted-spare").is_visible()
        assert not errors


@pytest.mark.parametrize("device", ["computer", "phone"])
def test_somebody_new_is_led_through_studio(tmp_path, browser, device):
    prompt = "creatures/new-creature/prompts/system.md"
    script = []
    for said in ("You know tea.\n", "You know tea. You are brief.\n"):
        script += [
            {"response": "", "calls": [["read", {"path": prompt}]]},
            {"response": "", "calls": [["write", {"path": prompt, "content": said}]]},
            {"response": "Done."},
        ]
    # Every creature goes through the script from its start.
    kt = Kt(
        tmp_path / "home",
        [{"match": "Which tea", "response": "Oolong today."}, *script],
    )
    knows = json.dumps({**KNOWS_KT, "kt.lessons.new": True})
    (tmp_path / "home" / "kt" / "ui_prefs.json").write_text(knows, "utf-8")
    on_phone = device == "phone"
    more = (
        {**PHONE, "is_mobile": True}
        if on_phone
        else {"viewport": {"width": 1280, "height": 860}}
    )
    errors = []
    with kt.serve() as server:
        server.post("/api/setup/approvals", {"choice": "free"})
        page = browser.new_context(**more, locale="en-US").new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))

        def framed(control):
            page.locator(f"[data-pointed][data-control='{control}']").wait_for(
                timeout=SHOWN
            )
            page.locator("[data-test=point-note]:visible").wait_for(timeout=SHOWN)
            return page.locator(f"[data-control='{control}']:visible").first

        def opened(tab):
            if on_phone:
                framed(tab).click()

        def go_on(control):
            framed(control)
            page.locator("[data-test=point-next]").click()

        page.goto(f"{server.url}/?open=studio")
        page.locator("[data-test=lesson-ask-studio-yes]").click(timeout=SHOWN)
        framed("studio.sentence").fill("Know tea")
        page.keyboard.press("Tab")
        framed("studio.begin").click()
        opened("studio.design")
        go_on("studio.who")
        opened("studio.keeper")
        box = framed("studio.say")
        box.locator("textarea").fill("Be brief")
        box.locator("button:has(.i-carbon-send)").last.click()
        opened("studio.design")
        framed("studio.back").click()
        framed("studio.add:tools").click()
        page.locator("[data-pointed][data-control^='studio.put:']").wait_for(
            timeout=SHOWN
        )
        page.locator("[data-control='studio.put:grep']").click()
        framed("studio.try").click()
        trial = framed("studio.try-say")
        trial.locator("textarea").fill("Which tea?")
        trial.locator("[data-test=say-send]").click()
        start = framed("studio.run")
        # Whoever goes on from here has read an answer.
        trial = server.get("/api/studio/raise/creatures/new-creature")["trial"]
        at = f"{trial['session_id']}/creatures/{trial['creature_id']}"
        assert "Oolong today." in json.dumps(server.get(f"/api/sessions/{at}/history"))
        start.click()
        page.locator("[data-test=point-note]").wait_for(state="detached", timeout=SHOWN)
        folder = kt.home / "kt" / "project" / "creatures" / "new-creature"
        wait_until_sync(
            lambda: "grep" in _read(folder / "config.yaml"),
            what="the tool from the shelf",
            timeout=SHOWN / 1000,
        )
        assert "brief" not in _read(folder / "prompts" / "system.md")

        assert "studio" in server.get("/api/lessons")["seen"]
        page.goto(f"{server.url}/?open=studio/start")
        page.locator("[data-test=studio-creature-new-creature]").wait_for(timeout=SHOWN)
        assert page.locator("[data-test=lesson-ask-studio]").count() == 0
        assert not errors
