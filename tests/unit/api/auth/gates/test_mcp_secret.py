"""Secret path never reaches downstream request logs or ungated discovery."""

import pytest
from starlette.responses import JSONResponse
from starlette.testclient import TestClient

from kohakuterrarium.api.auth.gates.mcp_secret import MCPSecretPath
from kohakuterrarium.hosting.records import SECRET_HEADER


def test_authentication_and_scope_redaction():
    async def endpoint(scope, receive, send):
        await JSONResponse(
            {
                k: scope[k].decode() if isinstance(scope[k], bytes) else scope[k]
                for k in ("path", "raw_path", "query_string")
            }
            | {"seen": secret in str(scope["headers"])}
        )(scope, receive, send)

    secret = "a" * 43
    client = TestClient(MCPSecretPath(endpoint, secret=secret))
    response = client.post("/mcp/" + secret + "?credential=hidden")
    clean = {"path": "/mcp", "raw_path": "/mcp", "query_string": "", "seen": False}
    assert response.json() == clean
    assert client.post("/mcp", headers={SECRET_HEADER: secret}).json() == clean
    for headers in ({SECRET_HEADER: "b" * 43}, {SECRET_HEADER: ""}):
        assert client.post("/mcp", headers=headers).status_code == 404
    right_header = {SECRET_HEADER: secret}
    assert client.post("/mcp/invalid", headers=right_header).status_code == 404
    for path in ("/mcp", "/mcp/invalid", "/mcp/" + secret + "/"):
        assert client.post(path).status_code == 404
    with pytest.raises(ValueError, match="token"):
        MCPSecretPath(endpoint, secret="guessable")
