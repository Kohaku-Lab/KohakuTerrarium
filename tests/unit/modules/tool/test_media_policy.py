"""Whether a picture of a tool is kept: the tool says it, a result may say otherwise."""

import pytest

from kohakuterrarium.modules.tool.media_policy import (
    METADATA_KEY,
    MediaPolicy,
    resolve_media_policy,
)

REFERENCE = MediaPolicy(persist=False, pinned=False)
FALLBACK = MediaPolicy(pinned=False, inline_fallback=True)


@pytest.mark.parametrize(
    "of_the_tool, of_the_result, used",
    [
        (None, None, MediaPolicy()),
        (REFERENCE, None, REFERENCE),
        (REFERENCE, "junk", REFERENCE),
        (REFERENCE, {"persist": True}, MediaPolicy(persist=True, pinned=False)),
        (REFERENCE, MediaPolicy(), MediaPolicy()),
        (FALLBACK, {"pinned": True}, MediaPolicy(inline_fallback=True)),
        (FALLBACK, {"inline_fallback": False}, MediaPolicy(pinned=False)),
        (REFERENCE, FALLBACK.to_dict(), FALLBACK),
    ],
)
def test_the_result_goes_before_the_tool(of_the_tool, of_the_result, used):
    tool = type("Tool", (), {"media_policy": of_the_tool} if of_the_tool else {})()
    metadata = {METADATA_KEY: of_the_result} if of_the_result else {}
    assert resolve_media_policy(tool, metadata) == used
    assert MediaPolicy().persist and MediaPolicy().pinned
