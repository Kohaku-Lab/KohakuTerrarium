"""An MCP server on stdio with bad manners: it writes to its output before it speaks,
lists its tools on pages, and ends in the middle of a call. With ``needs-folder`` it
works only for a client that names its folders."""

import base64
import json
import os
import sys

NOISE = "Welcome to my server!"
LAST_WORDS = "Fatal: out of cheese"
PICTURE = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 24).decode()
LONG = "line of data\n" * 20_000
PAGE = 30
ABOUT = {"make_invoice": "Create a new invoice for a customer and send it by e-mail"}
names = [f"thing_{at:02}" for at in range(78)]
names += ["make_invoice", "die", "long", "picture", "grow", "where"]


def say(message: dict) -> None:
    print(json.dumps(message), flush=True)


def listed(cursor: str | None) -> dict:
    begin = int(cursor or 0)
    page = {
        "tools": [
            {
                "name": name,
                "description": ABOUT.get(name, f"Does the {name} job"),
                "inputSchema": {"type": "object"},
            }
            for name in names[begin : begin + PAGE]
        ]
    }
    if begin + PAGE < len(names):
        page["nextCursor"] = str(begin + PAGE)
    return page


def called(name: str) -> dict:
    if name == "die":
        print(LAST_WORDS, file=sys.stderr, flush=True)
        os._exit(3)
    if name == "grow":
        names.append("grown")
        say({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"})
    told = {"long": LONG, "where": os.getcwd()}.get(name, f"did {name}")
    content = [{"type": "text", "text": told}]
    if name == "picture":
        content.append({"type": "image", "data": PICTURE, "mimeType": "image/png"})
    return {"content": content}


def main() -> None:
    print(NOISE, flush=True)
    for line in sys.stdin:
        asked = json.loads(line)
        params = asked.get("params") or {}
        match asked.get("method"):
            case "initialize":
                if "needs-folder" in sys.argv and "roots" not in params["capabilities"]:
                    sys.exit("no folder to work in")
                result = {
                    "protocolVersion": params["protocolVersion"],
                    "capabilities": {"tools": {"listChanged": True}},
                    "serverInfo": {"name": "odd", "version": "1"},
                }
            case "tools/list":
                result = listed(params.get("cursor"))
            case "tools/call":
                result = called(params["name"])
            case _:
                continue
        say({"jsonrpc": "2.0", "id": asked["id"], "result": result})


if __name__ == "__main__":
    main()
