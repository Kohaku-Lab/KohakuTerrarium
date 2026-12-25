"""E2E journey: a person changes a creature of an installed package in their own copy.

They open the package in Studio, start to change its creature, read there that an update
keeps their changes, and take a copy. What they had typed is in the copy, which
they save and can choose for a new session. They copy a tool of it too, and on a phone,
in the files of the Library, the creature once more. The package stays as installed.

Another one makes a creature with a tool of its own in the page, tries the tool there until
it answers, runs the creature, and takes both to a second computer as a package.

A third says in a sentence what they want. The keeper names and builds the creature, and
they take back one part of what it changed; the rest of the change stays. What its files
name and KT does not have is told over the trial, and handed to the keeper. The creature
before that and the one after answer the same question side by side, and one is kept. On a
tablet they open it with a finger, for which every button is large enough.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import shutil

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
TABLET = {
    "viewport": {"width": 1180, "height": 820},
    "has_touch": True,
    "is_mobile": True,
}
# The buttons of Studio and its rail that a finger cannot hit 21 px from their middle.
TOO_SMALL = """() => {
    const own = "[data-test=studio-app] button, [data-test=studio-rail] button"
    const small = []
    for (const button of document.querySelectorAll(own)) {
        if (button.closest(".kt-v2-transcript")) continue
        const { x, y, width, height } = button.getBoundingClientRect()
        const middle = [x + width / 2, y + height / 2]
        const hits = (dx, dy) =>
            button.contains(document.elementFromPoint(middle[0] + dx, middle[1] + dy))
        if (!hits(0, 0) || middle[1] < 130 || middle[1] > innerHeight - 30) continue
        if (![[-21, 0], [21, 0], [0, -21], [0, 21]].every((way) => hits(...way)))
            small.push(button.dataset.test || button.title || button.innerText)
    }
    return small
}"""
TOOL = 'class Knock:\n    """Knocks."""\n'
CONFIG = "name: helper\ndescription: Helps the crew.\nsystem_prompt: You help.\n"


def _read(file):
    """What ``file`` holds; nothing while Windows has it closed for being replaced."""
    try:
        return file.read_text("utf-8")
    except PermissionError:
        return ""


def _renamed(path, new) -> bool:
    """Whether ``path`` has its new name; Windows refuses while somebody reads it."""
    try:
        path.rename(new)
    except PermissionError:
        return False
    return True


def _write_code(page, code: str) -> None:
    """Replace what the code editor of the page holds."""
    page.locator(".monaco-editor:visible").first.click(timeout=SHOWN)
    page.keyboard.press("ControlOrMeta+A")
    page.keyboard.press("Delete")
    page.keyboard.insert_text(code)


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

        # In a narrow window the talk and the parts take turns.
        page.set_viewport_size({"width": 768, "height": 860})
        note.wait_for(state="hidden", timeout=SHOWN)
        page.locator("[data-test=raise-tab-parts]").click(timeout=SHOWN)
        note.wait_for(timeout=SHOWN)
        page.set_viewport_size({"width": 1280, "height": 860})

        page.locator("[data-test=raise-part-who]").click()
        about = page.get_by_placeholder("(no description)")
        assert about.input_value() == "Helps the crew."
        about.fill("Helps me.")
        page.locator("[data-test=raise-parts-back]").click()
        page.locator("[data-test=creature-copy]").click()
        note.wait_for(state="hidden", timeout=SHOWN)
        page.get_by_role("button", name="Save", exact=True).click(timeout=SHOWN)

        mine = project / "creatures" / "helper"
        wait_until_sync(
            lambda: "Helps me." in _read(mine / "config.yaml"),
            what="the saved copy",
            timeout=SHOWN / 1000,
        )

        # A save the disk refuses is said, and nothing typed is lost.
        config, kept = mine / "config.yaml", mine / "kept"
        wait_until_sync(
            lambda: _renamed(config, kept), what="the file, let go by the server"
        )
        config.mkdir()
        page.locator("[data-test=raise-part-who]").click()
        about.fill("Helps us all.")
        save = page.get_by_role("button", name="Save", exact=True)
        save.click(timeout=SHOWN)
        refused = page.get_by_text("Not saved, your changes are still here")
        refused.wait_for(timeout=SHOWN)
        assert about.input_value() == "Helps us all."
        config.rmdir()
        kept.rename(config)
        save.click(timeout=SHOWN)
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
            save.click(timeout=SHOWN)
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

        # From the creature: the new tool is plugged into it without being asked.
        renamed = page.locator("[data-test=studio-rail-creature-店員][aria-current]")
        renamed.wait_for(timeout=SHOWN)
        click("raise-part-does")
        click("pool-make-own")
        click("create-kind-tools")
        page.locator("[data-test=create-name]").fill("reserve")
        page.locator("[data-test=create-purpose]").fill("Reserves plants.")
        assert page.locator("[data-test=create-plug-店員]").is_checked()
        click("create-submit")

        # A mistake is shown with its line, and the tool answers once it is repaired.
        page.locator("[data-test=trial-text]").fill("three ferns", timeout=SHOWN)
        _write_code(page, 'return ToolResult(output=wanted + args["text"])')
        click("trial-run")
        shown = page.locator("[data-test=trial-line]", has_text="wanted + args")
        shown.wait_for(timeout=SHOWN)
        _write_code(page, 'return ToolResult(output="Kept: " + args["text"])')
        click("trial-run")
        answer = page.locator("[data-test=trial-output]", has_text="Kept: three ferns")
        answer.wait_for(timeout=SHOWN)

        # The creature runs, and from its session one is back at the creature.
        click("wiring-open-店員")
        click("creature-run")
        page.locator("[data-test=new-pwd-input]").fill(str(kt.work), timeout=SHOWN)
        click("new-submit")
        page.locator("[data-test=v2-tab-chat]").wait_for(timeout=SHOWN)
        page.locator("textarea:visible").last.fill("Three ferns.", timeout=SHOWN)
        page.keyboard.press("Enter")
        page.get_by_role("button", name="Allow once", exact=True).click(timeout=SHOWN)
        page.get_by_text("Reserved.", exact=True).first.wait_for(timeout=SHOWN)
        click("open-in-studio")
        page.locator("[data-test=slot-open-reserve]").wait_for(timeout=SHOWN)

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
        {"response": "It knows tea now."},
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
        who = page.locator("[data-test=raise-change-who]")
        does = page.locator("[data-test=raise-change-does]")
        who.wait_for(timeout=SHOWN)
        # The page looks for changed files every two seconds.
        page.locator("[data-test=raise-part-does]", has_text="write").wait_for(
            timeout=SHOWN
        )
        page.locator("[data-test=raise-before-does]").click(timeout=SHOWN)
        added = page.locator("[data-test=raise-words-does]", has_text="write")
        added.wait_for(timeout=SHOWN)
        assert "read" not in added.inner_text(), "what stayed is no change"

        # The marks are there after a reload too.
        page.reload()
        does.locator("[data-test=raise-take-back-does]").click(timeout=SHOWN)
        does.wait_for(state="hidden", timeout=SHOWN)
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
        page.get_by_role("button", name="Try", exact=True).click(timeout=SHOWN)
        page.locator("[data-test=raise-talk-trial] textarea:visible").last.fill(
            "How long?", timeout=SHOWN
        )
        page.keyboard.press("Enter")
        page.locator("[data-test=raise-mend-notes]").click(timeout=SHOWN)
        page.locator("[data-test=raise-talk-keeper]", has_text="no_such_tool").wait_for(
            timeout=SHOWN
        )

        # The one before the slip answers the same question beside it, and is kept.
        page.get_by_role("button", name="Try", exact=True).click()
        page.locator("[data-test=raise-compare-both]:enabled").click(timeout=SHOWN)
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
        titles = [row["title"] for row in server.get("/api/sessions/open")]
        assert "Sings to me" in titles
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
        does = tablet.locator("[data-test=raise-part-does]", has_text="read")
        does.wait_for(timeout=SHOWN)
        assert tablet.evaluate(TOO_SMALL) == []
        does.tap()
        tablet.locator("[data-test=raise-open-does]").wait_for(timeout=SHOWN)
        assert tablet.evaluate(TOO_SMALL) == []
        tablet.locator("[data-test=raise-side-try]").tap()
        tablet.locator("[data-test=raise-compare-both]:enabled").tap(timeout=SHOWN)
        tablet.locator("[data-test=raise-compare-keep-right]:enabled").wait_for(
            timeout=SHOWN
        )
        assert tablet.evaluate(TOO_SMALL) == []
        tablet.locator("[data-test=raise-compare-leave]").tap()
        tablet.locator("[data-test=raise-open-does]").wait_for(timeout=SHOWN)
        tablet.go_back()
        sentence.wait_for(timeout=SHOWN)
        tablet.go_back()
        tablet.locator("[data-test=studio-app]").wait_for(state="detached")
        assert not errors
