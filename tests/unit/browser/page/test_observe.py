"""``browser.observe``: one read of a page, its frames, and why a request was blocked."""

import pytest

from kohakuterrarium.browser.driver.protocol import FrameView, ProbeFrames
from kohakuterrarium.browser.errors import (
    BrowserTimeoutError,
    DialogOpenedError,
    DriverError,
)
from kohakuterrarium.browser.network.policy import NetworkPolicy
from kohakuterrarium.browser.network.proxy import EgressRecord
from kohakuterrarium.browser.page import snapshot as snap
from kohakuterrarium.browser.page.observe import (
    MAX_FRAME_ORIGINS,
    blocked_reason,
    cap_text,
    format_blocked_records,
    frame_owners,
    observe,
    origin_of,
    read_fresh,
)


@pytest.mark.parametrize(
    "url,origin",
    [
        ("https://a.test:8443/x?y#z", "https://a.test:8443"),
        ("about:blank", "about:blank"),
        ("http://[::1/", "http://[::1/"),
        ("not a url", "not a url"),
    ],
)
def test_origin_of(url, origin):
    assert origin_of(url) == origin


@pytest.mark.parametrize(
    "record,reason",
    [
        (("x.test", 80, "CONNECT", True, "loopback", "127.0.0.1"), "allow_loopback"),
        (("10.1.2.3", 80, "GET", True, "private"), "allow_private"),
        (("bad.test", 443, "CONNECT", True, "blocked_host"), "bad.test is in block_"),
        (("fine.test", 443, "CONNECT", True, "external"), "external"),
    ],
    ids=["address", "address_as_host", "host", "code_only"],
)
def test_why_a_request_was_blocked(record, reason):
    policy = NetworkPolicy(block_hosts=("bad.test",))
    record = EgressRecord(*record)
    assert reason in blocked_reason(record, policy)
    assert format_blocked_records([record], policy) == (
        f"Blocked 1 request:\n  {record.host}:{record.port} "
        f"({blocked_reason(record, policy)})"
    )


class Page:
    url = "http://a.test/"

    async def evaluate(self, expression, arg=None, *, ref=None, timeout):
        return 7

    async def snapshot(self, timeout):
        return '- button "Go" [ref=e1]\n- paragraph: hidden words here'

    async def probe(self, script, timeout):
        raise DialogOpenedError(None, "a confirm opened")

    async def title(self, timeout):
        return "A"


async def run(operation, timeout, what):
    return await operation()


async def test_a_dialog_during_the_probe_is_not_swallowed():
    with pytest.raises(DialogOpenedError):
        await observe(Page(), run, 1.0)


def test_cap_text_cuts_at_a_line_boundary():
    assert cap_text("abc", 10) == ("abc", 0)
    assert cap_text("one\ntwo\nthree", 9) == ("one\ntwo", 13)
    assert cap_text("x" * 20, 5) == ("xxxxx", 20)


class Secretive(Page):
    async def snapshot(self, timeout):
        return (
            '- button "Go" [ref=e1]\n- paragraph: token SECRET-1234\n- paragraph: tail'
        )

    async def probe(self, script, timeout):
        return ProbeFrames([{"hidden": [], "visible": [], "passwords": []}])


async def test_observe_redacts_before_parsing_and_reports_the_cut():
    obs = await observe(
        Secretive(),
        run,
        1.0,
        redact=lambda text: text.replace("SECRET-1234", "[secret:x]"),
        max_chars=60,
    )
    assert obs.cut_from == 70 and obs.raw_chars == 52
    assert obs.fresh == {"e1": ("button", "Go")}
    rendered = "\n".join(snap.line_of(n) for n in obs.nodes)
    assert "[secret:x]" in rendered and "SECRET" not in rendered
    assert "tail" not in rendered
    fresh = await read_fresh(Secretive(), run, 1.0, max_chars=30)
    assert fresh == {"e1": ("button", "Go")}


class Framed(Page):
    url = "https://shop.test/checkout"

    def __init__(
        self,
        frames: dict[str, str] | Exception | None = None,
        count=0,
        docs: dict[str, float] | None = None,
    ):
        self.frames = frames if frames is not None else {}
        self.count = count
        self.docs = docs or {}
        self.asked: list[list[str]] = []

    async def snapshot(self, timeout):
        lines = [
            "- iframe [ref=e2]:",
            '  - textbox "Card" [ref=f1e1]',
            "- iframe [ref=e3]:",
            '  - button "Help" [ref=f2e1]',
            "- iframe [ref=e4]:",
            "  - text: inline",
            "- generic [ref=e5]:",
            "  - iframe [ref=e6]:",
            '    - button "Ad" [ref=f3e1]',
        ]
        lines += [f"- iframe [ref=e{100 + i}]" for i in range(self.count)]
        return "\n".join(lines)

    async def probe(self, script, timeout):
        return ProbeFrames([])

    async def frame_views(self, refs, timeout):
        self.asked.append(list(refs))
        if isinstance(self.frames, Exception):
            raise self.frames
        known = {**dict.fromkeys(self.docs, ""), **self.frames}
        return {
            ref: FrameView(url, self.docs.get(ref))
            for ref, url in known.items()
            if ref in refs
        }


def iframe_lines(obs) -> list[str]:
    return [snap.line_of(n) for n, _, _ in snap.walk(obs.nodes) if n.role == "iframe"]


class BaseUriFramed(Framed):
    """Every iframe carries its document URL as a ``- /baseURI:`` line of its own.

    ``e6`` is an iframe nested in another frame's content (``e5``).
    """

    async def snapshot(self, timeout):
        return (
            "- iframe [ref=e2]:\n"
            "  - /baseURI: https://pay.test/card?session=abc\n"
            '  - textbox "Card" [ref=f1e1]\n'
            "- iframe [ref=e3]:\n"
            "  - /baseURI: https://shop.test/help\n"
            '  - link "Help" [ref=f2e1]:\n'
            "    - /url: https://shop.test/help?from=frame\n"
            "- iframe [ref=e5]:\n"
            "  - /baseURI: https://shop.test/inner\n"
            "  - iframe [ref=e6]:\n"
            "    - /baseURI: https://ads.test/x?slot=7\n"
            '    - button "Ad" [ref=f3e1]'
        )


SLOW = BrowserTimeoutError("slow")
DETACHED = DriverError("frame detached")


@pytest.mark.parametrize(
    "url,origin",
    [
        ("https://shop.test/help", ""),
        ("https://pay.test:8443/card?session=abc", "https://pay.test:8443"),
        ("HTTPS://user:pw@pay.test/x", "https://pay.test"),
        ("http://[::1]:9000/ad", "http://[::1]:9000"),
        ("https://tok-SECRET.pay.test/x", "https://tok-[secret:k].pay.test"),
        ("about:srcdoc", ""),
        ("chrome-error://chromewebdata/", ""),
    ],
    ids=["own", "port", "login", "ipv6", "secret", "srcdoc", "error_page"],
)
async def test_a_frame_from_another_origin_names_its_origin(url, origin):
    page = Framed({"e2": url, "e6": url})
    obs = await observe(
        page, run, 1.0, redact=lambda text: text.replace("SECRET", "[secret:k]")
    )
    assert page.asked == [["e2", "e3", "e4", "e6"]]
    mark = f" [origin={origin}]" if origin else ""
    assert iframe_lines(obs) == [
        f"iframe [ref=e2]{mark}:",
        "iframe [ref=e3]:",
        "iframe [ref=e4]:",
        f"iframe [ref=e6]{mark}:",
    ]
    assert obs.fresh["e2"] == ("iframe", "")


@pytest.mark.parametrize("failure", [None, SLOW, DETACHED], ids=["", "slow", "gone"])
async def test_the_address_of_a_frame_is_dropped_but_its_origin(failure):
    views = {
        "e2": "https://pay.test/card?session=abc",
        "e6": "https://ads.test/x?slot=7",
    }
    page = BaseUriFramed(failure or views, docs={"e2": 21.0, "e3": 22.0, "e6": 23.0})
    obs = await observe(page, run, 1.0)
    text = snap.to_text(obs.nodes)
    for part in ("/baseURI", "session=abc", "slot=7"):
        assert part not in text
    assert "- /url: https://shop.test/help?from=frame" in text, "a link keeps its own"
    pay, ads = (
        ("", "")
        if failure
        else (" [origin=https://pay.test]", " [origin=https://ads.test]")
    )
    assert iframe_lines(obs) == [
        f"iframe [ref=e2]{pay}:",
        "iframe [ref=e3]:",
        "iframe [ref=e5]:",
        f"iframe [ref=e6]{ads}:",
    ]
    assert snap.to_text(obs.raw).count("/baseURI") == 4
    assert obs.fresh == snap.fingerprints(obs.raw)
    assert frame_owners(obs.raw) == frame_owners(obs.nodes)
    assert obs.frame_docs == ({} if failure else {"f1": 21.0, "f2": 22.0, "f3": 23.0})


async def test_frame_documents_are_keyed_by_the_ref_prefix_of_their_content():
    page = Framed({"e2": "https://pay.test/x"}, docs={"e2": 11.5, "e4": 12.5, "e6": 13})
    obs = await observe(page, run, 1.0)
    assert obs.frame_docs == {"f1": 11.5, "f3": 13}


async def test_a_dialog_during_the_frame_read_is_not_swallowed():
    with pytest.raises(DialogOpenedError):
        await observe(Framed(DialogOpenedError(None, "an alert opened")), run, 1.0)


async def test_frame_reads_are_capped_and_skipped_without_frames():
    page = Framed(count=MAX_FRAME_ORIGINS * 2)
    await observe(page, run, 1.0)
    assert len(page.asked[0]) == MAX_FRAME_ORIGINS
    plain = Framed()
    plain.snapshot = Page().snapshot
    await observe(plain, run, 1.0)
    assert plain.asked == []


def test_frame_owners_maps_each_content_prefix_to_its_iframe():
    text = (
        '- button "Top" [ref=e1]\n'
        "- iframe [ref=e2]:\n"
        '  - button "Outer" [ref=f1e1]\n'
        "  - iframe [ref=f1e2]:\n"
        '    - textbox "Inner" [ref=f2e1]\n'
        "- iframe [ref=e3]\n"
    )
    assert frame_owners(snap.parse(text)) == {"f1": "e2", "f2": "f1e2"}
    assert frame_owners(snap.parse('- button "x" [ref=e1]')) == {}
