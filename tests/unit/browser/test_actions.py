"""``browser.actions``: what a list of actions may say, and how it is carried out.

Lists that find controls by name, wait and repeat are in ``test_longer_lists.py``.
"""

import asyncio
import json

import pytest

from kohakuterrarium.browser.actions.find import Look
from kohakuterrarium.browser.actions.kinds import (
    LONG_LIST_S,
    Action,
)
from kohakuterrarium.browser.actions.parse import parse_actions
from kohakuterrarium.browser.actions.report import (
    DONE,
    FAILED,
    PENDING,
    SKIPPED,
    BatchReport,
    format_details,
    format_report,
)
from kohakuterrarium.browser.actions.run import run_batch
from kohakuterrarium.browser.errors import (
    ActionFailedError,
    ActionSpecError,
    DialogOpenedError,
    DialogPendingError,
    DriverDisconnectedError,
    DriverError,
    NotFileInputError,
    PageClosedError,
)
from kohakuterrarium.errors import InvalidRequestError
from tests.helpers.waiting import finish_within, wait_until

CLICK = {"kind": "click", "ref": "e5"}


class TestParseShapes:
    @pytest.mark.parametrize(
        "value",
        [
            [CLICK],
            CLICK,
            json.dumps([CLICK]),
            {"actions": [CLICK]},
            json.dumps({"actions": [CLICK]}),
            [{"action": "click", "ref": "e5"}],
            f"Clicking now:\n```json\n{json.dumps([CLICK])}\n```\n",
            f"actions = {json.dumps([CLICK])} then done",
        ],
        ids=[
            "list",
            "one",
            "json",
            "wrapped",
            "wrapped_json",
            "alias",
            "fenced",
            "in_a_sentence",
        ],
    )
    def test_a_list_is_read_in_every_shape_models_send(self, value):
        assert parse_actions(value) == [Action(index=0, kind="click", ref="e5")]

    @pytest.mark.parametrize(
        "value,message",
        [
            ("no json here", "must be a JSON list"),
            ("[{broken", "not valid JSON"),
            ([], "is empty"),
            (42, "must be a list"),
            (["click"], r"actions\[0\]: each action must be an object"),
        ],
    )
    def test_shape_errors(self, value, message):
        with pytest.raises(ActionSpecError, match=message) as caught:
            parse_actions(value)
        assert isinstance(caught.value, InvalidRequestError)


class TestValidation:
    @pytest.mark.parametrize(
        "item,message",
        [
            ({"ref": "e1"}, r"actions\[0\]: missing 'kind'"),
            ({"kind": "tap"}, r"unknown kind 'tap'; one of open, click, type"),
            (
                {"kind": "click", "ref": "e1", "value": 1},
                r"actions\[0\] \(click\): unknown field 'value'; allowed:",
            ),
            ({"kind": "click"}, r"\(or 'role' and 'name', or 'x' and 'y'"),
            ({"kind": "click", "ref": "button"}, "must be a ref from a snapshot"),
            ({"kind": "click", "x": 1}, "field 'y' is required"),
            ({"kind": "click", "x": -5, "y": 1}, "between 0 and 100000"),
            ({"kind": "click", "x": "a", "y": 1}, "must be a number"),
            ({"kind": "click", "x": True, "y": 1}, "must be a number"),
            ({"kind": "click", "ref": "e1", "button": "side"}, "one of left"),
            ({"kind": "click", "ref": "e1", "double": "yes"}, "true or false"),
            ({"kind": "click", "ref": "e1", "modifiers": ["Hyper"]}, "modifiers"),
            ({"kind": "type", "ref": "e1", "text": 5}, "must be a string"),
            ({"kind": "type", "ref": "e1", "text": "x" * 10001}, "longer than"),
            ({"kind": "type"}, "needs text, and a target"),
            ({"kind": "type", "secret": "pw"}, "field 'ref' is required"),
            ({"kind": "scroll", "x": 5}, "field 'y' is required"),
            ({"kind": "select", "ref": "e1"}, "non-empty list of option labels"),
            ({"kind": "select", "ref": "e1", "values": [1]}, "option labels"),
            ({"kind": "press"}, "field 'key' is required"),
            ({"kind": "press", "key": ""}, "field 'key' is required"),
            ({"kind": "click", "ref": "e1", "key": "a"}, "does not apply to click"),
            ({"kind": "drag", "ref": "e1"}, r"field 'to' is required \(or 'to_x'"),
            ({"kind": "drag", "to": "e1"}, r"field 'ref' is required \(or 'x' and 'y'"),
            ({"kind": "drag", "ref": "e1", "to_x": 1}, "field 'to_y' is required"),
            ({"kind": "hover"}, r"\(or 'role' and 'name', or 'x' and 'y'"),
            ({"kind": "hover", "x": 1}, "field 'y' is required"),
            ({"kind": "upload", "ref": "e1"}, "indexes into the call's 'files'"),
            ({"kind": "upload", "ref": "e1", "files": ["a"]}, "integer indexes"),
            ({"kind": "upload", "ref": "e1", "files": [2]}, "out of range"),
            ({"kind": "wait"}, "'text', 'text_gone' or 'seconds' above 0; set one"),
            ({"kind": "wait", "seconds": -1}, "between 0 and 600"),
            ({"kind": "wait", "seconds": LONG_LIST_S + 1}, "between 0 and 600"),
            ({"kind": "dialog", "accept": "maybe"}, "true or false"),
            ({"kind": "click", "nth": 2}, "goes with 'role' and 'name'"),
            ({"kind": "click", "name": "Go", "nth": -1}, "'nth' must be a whole"),
            ({"kind": "click", "name": "Go", "nth": "last"}, "'nth' must be a whole"),
            ({"kind": "drag", "name": "Go", "to": "e1"}, "does not apply to drag"),
            ({"kind": "wait", "until": {"title": "x"}}, "it holds none; write one"),
            ({"kind": "wait", "text": "a", "text_gone": "b"}, "waits for text and"),
            ({"kind": "open"}, "field 'url' is required"),
            ({"kind": "click", "ref": "e1", "url": "http://a.test"}, "does not apply"),
            ({"kind": "click", "row": "Anna"}, "'row' goes with 'role' and 'name'"),
            (
                {"kind": "wait", "until": {"text": "a", "control": {"name": "b"}}},
                "it holds two conditions; write one",
            ),
            ({"kind": "wait", "until": {"control": {"label": "b"}}}, "has no 'label'"),
            ({"kind": "repeat", "times": 2}, "'steps' must be a list of actions"),
            ({"kind": "repeat", "steps": [CLICK]}, "needs 'times' or 'until'"),
            ({"kind": "repeat", "steps": [CLICK], "times": 1.5}, "whole number"),
            (
                {"kind": "repeat", "times": 2, "steps": [CLICK, {"kind": "press"}]},
                r"actions\[0\].steps\[1\] \(press\): field 'key' is required",
            ),
        ],
    )
    def test_errors_name_index_and_field(self, item, message):
        with pytest.raises(ActionSpecError, match=message):
            parse_actions([item], files=["/a"])

    def test_error_names_the_failing_index(self):
        with pytest.raises(ActionSpecError, match=r"actions\[2\] \(hover\)"):
            parse_actions([CLICK, CLICK, {"kind": "hover"}])

    @pytest.mark.parametrize(
        "slowly,secrets,says",
        [
            (False, ["bank"], "unknown secret 'pw'; known secrets: bank"),
            (False, [], "none are configured"),
            (True, ["pw"], "a secret cannot be typed slowly"),
            ("true", ["pw"], "set slowly to false or remove it"),
            ("True", ["pw"], "a secret cannot be typed slowly"),
        ],
        ids=["unknown", "none", "slowly", "slowly_as_text", "slowly_as_word"],
    )
    def test_a_secret_that_cannot_be_typed_is_refused(self, slowly, secrets, says):
        item = {"kind": "type", "ref": "e1", "secret": "pw", "slowly": slowly}
        with pytest.raises(ActionSpecError) as info:
            parse_actions([item], secrets=secrets)
        assert str(info.value).startswith("actions[0] (type): ")
        assert says in str(info.value)

    @pytest.mark.parametrize("secrets", [["pw"], None], ids=["known", "not_checked"])
    def test_a_secret_and_slow_plain_text_are_allowed(self, secrets):
        secret, plain = parse_actions(
            [
                {"kind": "type", "ref": "e1", "secret": "pw", "slowly": False},
                {"kind": "type", "ref": "e2", "text": "abc", "slowly": True},
            ],
            secrets=secrets,
        )
        assert (secret.secret, secret.text, secret.slowly) == ("pw", None, False)
        assert (plain.text, plain.slowly) == ("abc", True)

    def test_values_are_normalised(self):
        parsed = parse_actions(
            [
                {"kind": "click", "x": "10.5", "y": 3, "modifiers": "Shift"},
                {"kind": "type", "ref": " e2 ", "text": "", "submit": "true"},
                {"kind": "select", "ref": "e3", "values": "Red"},
                {"kind": "scroll"},
                {"kind": "upload", "ref": "e4", "files": 0},
                {"kind": "check", "ref": "e5"},
                {"kind": "dialog"},
            ],
            files=["/a"],
        )
        assert (parsed[0].x, parsed[0].modifiers) == (10.5, ("Shift",))
        assert (parsed[1].ref, parsed[1].text, parsed[1].submit) == ("e2", "", True)
        assert parsed[2].values == ("Red",)
        assert (parsed[3].dx, parsed[3].dy) == (0.0, 600.0)
        assert parsed[4].files == (0,)
        assert parsed[5].checked is True
        assert parsed[6].accept is True

    @pytest.mark.parametrize(
        "item,label",
        [
            ({"kind": "click", "ref": "e1"}, "click e1"),
            ({"kind": "click", "x": 3, "y": 4.5}, "click at (3, 4.5)"),
            ({"kind": "type", "ref": "e1", "text": "secret words"}, "type e1"),
            ({"kind": "type", "text": "secret words"}, "type at the focus"),
            (
                {"kind": "scroll", "x": 3, "y": 4, "dy": 50},
                "scroll by (0, 50) at (3, 4)",
            ),
            ({"kind": "press", "key": "Enter"}, "press Enter"),
            ({"kind": "press", "key": "a", "ref": "e2"}, "press a on e2"),
            ({"kind": "drag", "ref": "e1", "to": "e2"}, "drag e1 to e2"),
            ({"kind": "wait", "seconds": 2}, "wait 2 s"),
            ({"kind": "wait", "text": "x"}, "wait for text"),
            ({"kind": "wait", "text_gone": "x"}, "wait for text gone"),
            ({"kind": "dialog", "accept": False}, "dialog dismiss"),
            ({"kind": "scroll", "dy": -100}, "scroll by (0, -100)"),
            ({"kind": "scroll", "ref": "e3"}, "scroll e3"),
            ({"kind": "hover", "ref": "e3"}, "hover e3"),
            (
                {"kind": "click", "role": "Button", "name": " Load  more", "nth": 2},
                'click button "Load more" (nth 2)',
            ),
            (
                {"kind": "wait", "until": {"control_gone": {"name": "Next"}}},
                'wait for "Next" gone',
            ),
            (
                {"kind": "repeat", "steps": [CLICK], "until": {"text": "x"}},
                "repeat until text",
            ),
            ({"kind": "hover", "x": 5, "y": 6}, "hover at (5, 6)"),
            ({"kind": "drag", "x": 1, "y": 2, "to": "e4"}, "drag (1, 2) to e4"),
            ({"kind": "drag", "ref": "e1", "to_x": 3, "to_y": 4}, "drag e1 to (3, 4)"),
        ],
    )
    def test_labels_never_show_typed_text(self, item, label):
        assert parse_actions([item])[0].label == label


class FakePage:
    """Records every driver call; ``raises`` maps a call to what it ends with."""

    def __init__(self):
        self.calls = []
        self.raises: dict[str, BaseException] = {}

    def __getattr__(self, name):
        async def primitive(*args, **kwargs):
            self.calls.append((name, *args, *([kwargs] if kwargs else [])))
            if name in self.raises:
                raise self.raises[name]
            return ["x"] if name == "select" else None

        return primitive


class FakeContext:
    """A minimal ActionContext recording what the batch asked of it."""

    def __init__(self, files=()):
        self.page = FakePage()
        self.timeout = 1.0
        self.nav_timeout = 0.0
        self.files = list(files)
        self.events = []
        self.pending = False
        self.bad_refs = set()
        self.refused_secret = ""
        self.pause_error: BaseException | None = None
        self.blocked_after: dict[int, str] = {}
        self.settle_s = 0.0
        self.done = 0
        self.taken_after: int | None = None

    def begin(self, action):
        return "the user took over" if self.done == self.taken_after else ""

    def require_no_dialog(self):
        if self.pending:
            raise DialogPendingError("a dialog is waiting")

    async def type_secret(self, name, ref):
        self.events.append(("type_secret", name, ref))
        if self.refused_secret:
            raise ActionFailedError(self.refused_secret)

    async def check_ref(self, ref):
        self.events.append(("check", ref))
        if ref in self.bad_refs:
            raise ActionFailedError(f"ref {ref} is stale")
        return ref

    async def on_page(self, ref):
        return True

    async def cover_of(self, ref):
        return ""

    async def watch(self, ref):
        return None

    async def look(self):
        return Look("http://a.test/", [])

    async def call(self, operation, timeout):
        return await asyncio.wait_for(operation(), timeout)

    async def settle(self):
        self.events.append("settle")
        await asyncio.sleep(self.settle_s)

    async def answer_dialog(self, accept, text):
        self.events.append(("answer", accept, text))
        return "answered"

    def action_done(self, top):
        self.done += 1
        self.events.append("done")

    def blocked_landing(self):
        return self.blocked_after.get(self.done)

    async def pause(self, seconds):
        self.events.append(("pause", seconds))
        if self.pause_error is not None:
            raise self.pause_error


@pytest.fixture
def ctx():
    return FakeContext(files=["/a", "/b"])


async def run(items, ctx, **limits) -> tuple[list[str], BatchReport]:
    """The status of each action, and the report."""
    report = await run_batch(parse_actions(items, files=ctx.files), ctx, **limits)
    return [outcome.status for outcome in report.outcomes], report


HOVER = {"kind": "hover", "ref": "e6"}
NOTE = {"kind": "type", "ref": "e1", "text": "my private note"}
PLAIN = {"button": "left", "click_count": 1, "modifiers": (), "timeout": 1.0}


class TestKinds:
    @pytest.mark.parametrize(
        "item,calls,reason",
        [
            (CLICK, [("click", "e5", PLAIN)], ""),
            (
                {**CLICK, "button": "right", "double": True, "modifiers": ["Shift"]},
                [
                    (
                        "click",
                        "e5",
                        {
                            **PLAIN,
                            "button": "right",
                            "click_count": 2,
                            "modifiers": ("Shift",),
                        },
                    )
                ],
                "",
            ),
            (
                {"kind": "click", "x": 3, "y": 4},
                [("click_at", 3.0, 4.0, PLAIN)],
                "",
            ),
            (NOTE, [("fill", "e1", "my private note", 1.0)], "typed 15 characters"),
            (
                {**NOTE, "submit": True},
                [
                    ("fill", "e1", "my private note", 1.0),
                    ("press", "e1", "Enter", 1.0),
                ],
                "typed 15 characters and pressed Enter",
            ),
            (
                {**NOTE, "text": "abcd", "slowly": True},
                [("fill", "e1", "", 1.0), ("type_text", "e1", "abcd", 1.2)],
                "typed 4 characters",
            ),
            (
                {"kind": "select", "ref": "e1", "values": ["Red"]},
                [("select", "e1", ("Red",), 1.0)],
                "1 option selected",
            ),
            (
                {"kind": "check", "ref": "e1", "checked": False},
                [("set_checked", "e1", False, 1.0)],
                "unchecked",
            ),
            ({"kind": "press", "key": "a"}, [("press", None, "a", 1.0)], ""),
            (HOVER, [("hover", "e6", 1.0)], ""),
            ({"kind": "hover", "x": 1, "y": 2}, [("hover_at", 1.0, 2.0, 1.0)], ""),
            (
                {"kind": "scroll", "ref": "e1"},
                [("scroll_into_view", "e1", 1.0)],
                "",
            ),
            ({"kind": "scroll", "dy": -9}, [("wheel", 0.0, -9.0, 1.0, None)], ""),
            (
                {"kind": "drag", "ref": "e1", "to": "e2"},
                [("drag", "e1", "e2", 1.0)],
                "",
            ),
            (
                {"kind": "drag", "x": 1, "y": 2, "to_x": 3, "to_y": 4},
                [("drag_between", (1.0, 2.0), (3.0, 4.0), 1.0)],
                "",
            ),
            (
                {"kind": "drag", "ref": "e1", "to_x": 5, "to_y": 6},
                [("drag_between", "e1", (5.0, 6.0), 1.0)],
                "",
            ),
            (
                {"kind": "upload", "ref": "e1", "files": [1]},
                [("set_input_files", "e1", ["/b"], 1.0)],
                "1 file attached",
            ),
            ({"kind": "wait", "seconds": 0.5}, [], ""),
            ({"kind": "dialog", "text": "hi"}, [], "answered"),
        ],
        ids=lambda value: value.get("kind") if isinstance(value, dict) else "",
    )
    async def test_each_kind_reaches_its_driver_call(self, ctx, item, calls, reason):
        statuses, report = await run([item], ctx)
        assert statuses == [DONE] and report.outcomes[0].reason == reason
        assert ctx.page.calls == calls
        checked = [ref for ref in (item.get("ref"), item.get("to")) if ref]
        assert [e[1] for e in ctx.events if e[0] == "check"] == checked
        assert ("settle" in ctx.events) is (item["kind"] != "wait")
        own = {"wait": ("pause", 0.5), "dialog": ("answer", True, "hi")}
        assert item["kind"] not in own or ctx.events[0] == own[item["kind"]]

    async def test_an_upload_to_a_button_goes_through_the_file_dialog(self, ctx):
        ctx.page.raises["set_input_files"] = NotFileInputError("not a file input")
        _, report = await run([{"kind": "upload", "ref": "e1", "files": [0, 1]}], ctx)
        assert ctx.page.calls[-1] == ("choose_files", "e1", ["/a", "/b"], 1.0)
        assert report.outcomes[0].reason == "2 files chosen via the file dialog"

    @pytest.mark.parametrize(
        "submit,refused,calls,reason",
        [
            (False, "", [], "typed secret pw"),
            (
                True,
                "",
                [("press", "e1", "Enter", 1.0)],
                "typed secret pw and pressed Enter",
            ),
            (True, "refused: wrong origin", [], "refused: wrong origin"),
        ],
        ids=["typed", "submitted", "refused"],
    )
    async def test_a_secret_goes_only_through_its_own_step(
        self, ctx, submit, refused, calls, reason
    ):
        ctx.refused_secret = refused
        item = {"kind": "type", "ref": "e1", "secret": "pw", "submit": submit}
        statuses, report = await run([item], ctx)
        assert ctx.events[:2] == [("check", "e1"), ("type_secret", "pw", "e1")]
        assert ctx.page.calls == calls, "no plain typing, and no Enter when refused"
        assert statuses == [FAILED if refused else DONE]
        assert report.outcomes[0].reason == reason


class TestRunBatch:
    async def test_it_settles_after_each_and_stops_at_the_first_failure(self, ctx):
        ctx.bad_refs.add("e6")
        statuses, report = await run([CLICK, CLICK, HOVER, CLICK], ctx)
        assert statuses == [DONE, DONE, FAILED, SKIPPED] and not report.ok
        assert ctx.events == [("check", "e5"), "done", "settle"] * 2 + [("check", "e6")]
        assert format_report(report) == (
            "Actions: 2 of 4 done; stopped at 3 (failed)\n"
            "1. click e5: done\n"
            "2. click e5: done\n"
            "3. hover e6: failed — ref e6 is stale\n"
            "4. click e5: not executed"
        )

    @pytest.mark.parametrize(
        "error,status,reason",
        [
            (DialogOpenedError(None, "a confirm opened"), PENDING, "a confirm opened"),
            (DriverDisconnectedError("x"), FAILED, "the browser closed unexpectedly"),
            (PageClosedError("x"), FAILED, "the tab was closed"),
        ],
        ids=["dialog", "browser_lost", "tab_closed"],
    )
    async def test_what_interrupts_an_action_ends_the_list(
        self, ctx, error, status, reason
    ):
        ctx.page.raises["click"] = error
        statuses, report = await run([CLICK, CLICK], ctx)
        assert statuses == [status, SKIPPED]
        assert (report.outcomes[0].reason, report.outcomes[0].detail) == (reason, "")
        assert report.lost is isinstance(error, DriverDisconnectedError)

    async def test_a_waiting_dialog_blocks_every_kind_but_its_answer(self, ctx):
        ctx.pending = True
        statuses, _ = await run([{"kind": "dialog"}, CLICK], ctx)
        assert statuses == [DONE, PENDING] and ctx.page.calls == []

    async def test_a_dialog_during_a_pause_is_pending(self, ctx):
        ctx.pause_error = DialogOpenedError(None, "a confirm dialog opened")
        statuses, _ = await run([{"kind": "wait", "seconds": 5}, CLICK], ctx)
        assert statuses == [PENDING, SKIPPED]

    async def test_typed_text_and_text_of_the_page_stay_out_of_the_report(self, ctx):
        ctx.page.raises["fill"] = DriverError(
            "cannot fill 'my private note'", detail="page says 'my private note'"
        )
        _, report = await run([NOTE], ctx)
        assert report.outcomes[0].reason == "cannot fill '[typed text]'"
        assert format_details(report) == "Action 1: page says '[typed text]'"
        assert "page says" not in format_report(report)

    async def test_a_cancel_ends_the_list(self, ctx):
        started, ended = asyncio.Event(), []

        async def hang(*args, **kwargs):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                ended.append(True)

        ctx.timeout, ctx.page.click = 60.0, hang
        task = asyncio.create_task(run([CLICK], ctx))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await wait_until(lambda: ended, timeout=5)

    async def test_a_blocked_landing_fails_that_action_and_stops(self, ctx):
        ctx.blocked_after[2] = "it led to c.test, which the policy blocked"
        statuses, report = await run(
            [CLICK, {"kind": "wait", "seconds": 0.01}, CLICK], ctx
        )
        assert statuses == [DONE, FAILED, SKIPPED] and len(ctx.page.calls) == 1
        assert report.outcomes[1].reason == "it led to c.test, which the policy blocked"


class TestTimeLimits:
    async def test_an_action_that_hangs_ends_the_list(self, ctx):
        ctx.timeout = 60.0

        async def hang(*args, **kwargs):
            await asyncio.Event().wait()

        ctx.page.hover = hang
        statuses, report = await finish_within(
            run([CLICK, HOVER, CLICK], ctx, hung_s=0.1), "the batch", 5
        )
        assert statuses == [DONE, FAILED, SKIPPED] and len(ctx.page.calls) == 1
        assert report.outcomes[1].reason == "it hung: it had not ended after 0.1 s"

    async def test_a_list_that_goes_on_is_not_cut_where_one_action_would_be(self, ctx):
        ctx.settle_s = 0.05
        statuses, _ = await run([CLICK] * 30, ctx, hung_s=0.5)
        assert statuses == [DONE] * 30

    async def test_an_action_due_after_the_end_of_the_list_is_not_started(self, ctx):
        ctx.settle_s = 0.15
        statuses, report = await run([CLICK, CLICK, CLICK], ctx, list_s=0.1)
        assert statuses == [DONE, FAILED, SKIPPED] and len(ctx.page.calls) == 1
        assert report.outcomes[1].reason == (
            "not started: the list has run for 0.1 s, which is its limit"
        )
