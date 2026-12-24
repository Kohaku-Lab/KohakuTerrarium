import re

import pytest

from kohakuterrarium.api.remote_access.pairing.agent import device_name
from kohakuterrarium.api.remote_access.pairing.page import PAGE, PAGE_HEADERS

TEXT = PAGE.decode("utf-8")


def test_the_page_loads_nothing_and_its_policy_allows_only_itself():
    assert not re.search(r"<(link|img|iframe)|\bsrc=|https?://|@import|url\(", TEXT)
    policy = PAGE_HEADERS["Content-Security-Policy"]
    assert policy.startswith("default-src 'none'; script-src 'sha256-")
    assert "unsafe" not in policy and "frame-ancestors 'none'" in policy


def test_every_language_has_every_text():
    texts = TEXT[TEXT.index("const TEXTS") : TEXT.index("const POLL_MS")]
    rest = TEXT.replace(texts, "")
    blocks = re.split(r"\n  (?:\"?[\w-]+\"?): \{\n", texts)[1:]
    keys = [re.findall(r"^    (\w+): \[", block, re.MULTILINE) for block in blocks]
    assert len(blocks) == 6
    assert all(k == keys[0] for k in keys)
    assert set(re.findall(r'show\("(\w+)"', TEXT)) <= set(keys[0])
    assert [k for k in keys[0] if not re.search(rf"\b{k}\b", rest)] == []


@pytest.mark.parametrize(
    "agent, name",
    [
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15"
            " (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
            "iPhone, Safari",
        ),
        (
            "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/143.0.0.0 Mobile Safari/537.36",
            "Android, Chrome",
        ),
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like "
            "Gecko) Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0",
            "Windows, Edge",
        ),
        ("curl/8.0 <b>", ""),
    ],
)
def test_a_device_is_named_from_known_words_only(agent, name):
    assert device_name(agent) == name
