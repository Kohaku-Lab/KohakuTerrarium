"""Construct and optionally run the KohakuTerrarium HTTP API application."""

import uvicorn

from kohakuterrarium.api.app import create_app
from kohakuterrarium.hosting.ending import REQUESTS_SECONDS
from kohakuterrarium.hosting.interpreter import tune_server_interpreter
from kohakuterrarium.hosting.page_socket import PageSocket
from kohakuterrarium.hosting.quiet_server import IDLE_SECONDS
from kohakuterrarium.api.started import config_dirs, server_address_lines
from kohakuterrarium.utils.logging import configure_utf8_stdio
from kohakuterrarium.utils.network.host_api import announce as announce_host_api
from kohakuterrarium.utils.network.listening import keep_listening
from kohakuterrarium.utils.process.limits import lift_process_limits

configure_utf8_stdio(log=True)
lift_process_limits(log=True)
tune_server_interpreter()

_creatures_dirs, _terrariums_dirs = config_dirs()

app = create_app(
    creatures_dirs=_creatures_dirs,
    terrariums_dirs=_terrariums_dirs,
)

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="KohakuTerrarium API server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Auto-reload on code changes (dev only)",
    )
    args = parser.parse_args()

    url, *notes = server_address_lines(app, args.host, args.port)
    print(f"KohakuTerrarium API server: {url}", *notes, sep="\n  ", flush=True)
    announce_host_api(args.port)
    app.state.bound_host = args.host
    keep_listening()
    uvicorn.run(
        "kohakuterrarium.api.main:app" if args.reload else app,
        host=args.host,
        port=args.port,
        reload=args.reload,
        ws=PageSocket,
        timeout_keep_alive=IDLE_SECONDS,
        timeout_graceful_shutdown=REQUESTS_SECONDS,
    )
