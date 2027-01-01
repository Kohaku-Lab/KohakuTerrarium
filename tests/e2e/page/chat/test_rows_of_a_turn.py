"""A person presses the rows of a turn while it still runs.

A helper's row opens by itself with its first call. Somebody who presses it at that moment
wanted it open, and it is; the next press closes it, and it stays closed. The calls of an
answer are one line from the first one on, also when KT asked before some of them. A call
they opened stays open when others join it; each says what was answered, and so it is after
a reload and in the history.

The list of what runs stands still under the pointer: a Stop ends the work it stood beside,
though another one ended and a new one began meanwhile.
"""

import pytest
from playwright.sync_api import expect

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
SLOW = {"delay_per_chunk": 0.1, "chunk_size": 8}
GLOB = "[/glob]\n@@pattern={0}*\n[glob/]\n"
GAP = "." * 60 + "\n"
# Runs until a file of its name is there.
RUN = """[/bash]
@@command=python -c "import os, time; [time.sleep(0.1) for _ in iter(lambda: os.path.exists('{0}'), True)]"
@@run_in_background=true
[bash/]
"""
WRITE = "[/write]\n@@path={0}.md\nA jar.\n[write/]\n"
SCRIPT = [
    {
        "match": "Send somebody",
        "response": "[/explore]\nfind the jar\n[explore/]\n" + GAP * 3,
        **SLOW,
    },
    {"match": "find the jar", "response": GLOB.format("a")},
    {
        "match": "Look yourself",
        "response": "\n".join(GLOB.format(one) + " " * 60 for one in "abc"),
        **SLOW,
    },
    {"match": "Keep both", "response": GLOB.format("d") + WRITE.format("x")},
    {"match": "x.md", "response": WRITE.format("y")},
    {"match": "Start three", "response": "".join(map(RUN.format, "abc"))},
    {"match": "One more", "response": RUN.format("d")},
    {"response": "It is done."},
]

# Presses the row of the helper in the picture in which it opened, and says how it is then.
AT_ONCE = """() => new Promise((done) => {
  const look = () => {
    const button = document.querySelector("[data-calls] [data-testid=tool-toggle]")
    if (button?.getAttribute("aria-expanded") !== "true") return requestAnimationFrame(look)
    button.click()
    setTimeout(() => done(button.getAttribute("aria-expanded")), 300)
  }
  look()
})"""


# An open call among others under one head.
OPEN_CALL = "[data-calls] [data-testid=tool-toggle][aria-expanded=true]"


@pytest.fixture
def session(tmp_path, browser):
    """A page on a creature that writes, and the folder it works in."""
    kt = Kt(tmp_path / "home", SCRIPT)
    writer = tmp_path / "writer"
    writer.mkdir()
    (writer / "config.yaml").write_text(
        "name: writer\nsystem_prompt: You write.\ntool_format: bracket\n"
        "tools: [glob, bash, write]\nsubagents: [explore]\n"
        "plugins: [{name: permgate, options: {gated_tools: [write]}}]\n",
        encoding="utf-8",
    )
    with kt.serve() as server:
        server.post("/api/setup/approvals", {"choice": "ask"})
        sid = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(writer), "pwd": str(kt.work)},
        )["session_id"]
        page = browser.new_page(viewport={"width": 1200, "height": 900}, locale="en-US")
        page.goto(f"{server.url}/?open=session/{sid}")
        yield page, kt.work, server, sid


def say(page, text: str) -> None:
    words = page.locator("textarea:visible").last
    words.fill(text)
    words.press("Enter")


def rests(server, sid: str) -> None:
    def is_quiet() -> bool:
        row = server.get(f"/api/sessions/active/{sid}")
        return not any(one["is_processing"] for one in row["creatures"])

    wait_until_sync(is_quiet, what="the end of the turn", timeout=30)


def test_a_press_on_a_row_that_just_came_counts(session):
    page, _, server, sid = session
    say(page, "Send somebody")
    assert page.evaluate(AT_ONCE) == "true"
    helper = page.locator("[data-calls] [data-testid=tool-toggle]").first
    helper.press("Enter")
    page.get_by_text("It is done.").first.wait_for(timeout=SHOWN)
    assert helper.get_attribute("aria-expanded") == "false"

    say(page, "Look yourself")
    first = page.locator("[data-calls] [data-testid=tool-toggle]").nth(1)
    first.wait_for(timeout=SHOWN)
    first.press("Enter")
    # The second call puts both of them under one head.
    head = page.locator("[data-calls*='\\a ']")
    head.wait_for(timeout=SHOWN)
    opened = head.locator(OPEN_CALL)
    opened.wait_for(timeout=SHOWN)
    assert opened.count() == 1

    # KT asks before each of the two that write.
    rests(server, sid)
    say(page, "Keep both")
    allow = page.get_by_role("button", name="Allow once", exact=True)
    several = page.locator("[data-calls*='\\a ']").last
    allow.wait_for(timeout=SHOWN)
    # The line says which call waits; behind it stands also the one that has ended.
    expect(several).to_contain_text("x.md")
    several.locator("[data-testid=tool-toggle]").first.press("Enter")
    looked = several.locator("[data-calls]", has_text="d*")
    looked.locator("[data-testid=tool-toggle]").press("Enter")
    for name in ("x.md", "y.md"):
        page.locator("[data-calls]", has_text=name).last.wait_for(timeout=SHOWN)
        # The line opened above moved the card: its keys count once they lie still.
        allow.scroll_into_view_if_needed()
        page.wait_for_timeout(600)
        allow.click(timeout=SHOWN)
    rests(server, sid)
    kept = several.locator("[data-testid=tool-decision]", has_text="Allow once")
    expect(several).to_contain_text("write ×2")
    expect(kept).to_have_count(2)
    expect(several.locator(OPEN_CALL)).to_have_count(1)

    page.reload()
    several.wait_for(timeout=SHOWN)
    expect(kept).to_have_count(0)
    several.get_by_role("button").first.press("Enter")
    expect(kept).to_have_count(2)

    server.post(f"/api/sessions/active/{sid}/end", {})
    [saved] = server.get("/api/sessions")["sessions"]
    page.goto(f"{server.url}/?open=history/{saved['name']}")
    page.locator("button[title=Conversation]").click(timeout=SHOWN)
    expect(several).to_contain_text("write ×2", timeout=SHOWN)


def test_a_stop_ends_what_it_stood_beside(session):
    page, work, *_ = session
    say(page, "Start three")
    rows = page.locator("[data-test^=widget-job-]")
    page.locator("[data-test=v2-dock-jobs]").click()
    expect(rows).to_have_count(3, timeout=SHOWN)
    names = rows.evaluate_all("(all) => all.map((one) => one.dataset.test)")
    newest, middle, oldest = (page.locator(f"[data-test={name}]") for name in names)
    # Beside it may stand one for the command that it waits for.
    stop = middle.get_by_role("button", name="Stop", exact=True).bounding_box()
    page.mouse.move(stop["x"] + stop["width"] / 2, stop["y"] + stop["height"] / 2)

    (work / "c").touch()
    expect(newest).to_contain_text("Finished", timeout=SHOWN)
    say(page, "One more")
    expect(rows).to_have_count(4, timeout=SHOWN)
    page.mouse.down()
    page.mouse.up()
    expect(middle).to_contain_text("Finished", timeout=SHOWN)
    expect(oldest.get_by_role("button", name="Stop", exact=True)).to_be_visible()

    page.mouse.move(5, 5)
    expect(rows).to_have_count(2)
    # By keyboard the same: the row that has the focus stays and keeps it.
    first = rows.first.get_by_role("button")
    oldest.get_by_role("button").focus()
    page.keyboard.press("Shift+Tab")
    expect(first).to_be_focused()
    (work / "d").touch()
    expect(rows.first).to_contain_text("Finished", timeout=SHOWN)
    expect(first).to_be_focused()
    page.keyboard.press("Enter")
    expect(oldest.get_by_role("button", name="Stop", exact=True)).to_be_visible()
    (work / "a").touch()
