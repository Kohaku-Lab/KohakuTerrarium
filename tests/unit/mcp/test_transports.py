"""``mcp/transports.py``: the one list of MCP transports that the API, the ``kt``
command, the terminal UIs and the web page offer."""

import re
from pathlib import Path

import pytest

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.transports import (
    MCP_TRANSPORT_CHOICES,
    choice_for_transport,
    normalize_mcp_transport,
    parse_transport,
)

FRONTEND = Path(__file__).resolve().parents[3] / "src" / "kohakuterrarium-frontend"
WEB_TRANSPORTS = "src/features/settings/modules/mcpTransports.js"


def test_web_ui_offers_exactly_the_picker_choices():
    source = (FRONTEND / WEB_TRANSPORTS).read_text(encoding="utf-8")
    values = re.findall(r'value:\s*"([a-z_]+)"', source)
    assert tuple(values) == MCP_TRANSPORT_CHOICES


@pytest.mark.parametrize(
    ("typed", "stored", "runs_as"),
    [
        ("stdio", "stdio", "stdio"),
        ("", "stdio", "stdio"),
        (" SSE ", "sse", "sse"),
        ("http", "http", "sse"),
        ("streamable_http", "streamable_http", "streamable_http"),
        ("Streamable-HTTP", "streamable_http", "streamable_http"),
        ("streamablehttp", "streamable_http", "streamable_http"),
        ("http-streamable", "streamable_http", "streamable_http"),
    ],
)
def test_what_is_stored_shown_and_run_for_a_typed_name(typed, stored, runs_as):
    assert parse_transport(typed) == stored
    assert normalize_mcp_transport(typed) == runs_as
    assert choice_for_transport(stored) == runs_as


def test_an_unknown_name_is_refused_with_the_choices():
    with pytest.raises(MCPConfigError) as caught:
        parse_transport("websocket")
    assert str(caught.value) == (
        "Unknown transport 'websocket'; choose one of: stdio, streamable_http, "
        "sse (http is the old name of sse)"
    )
    with pytest.raises(MCPConfigError, match="Unknown transport"):
        normalize_mcp_transport("websocket")
    assert choice_for_transport("websocket") == "stdio"
    assert choice_for_transport(None) == "stdio"
