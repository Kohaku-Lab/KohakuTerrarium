"""Owned tunnel child with parent-pipe lifetime."""

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from kohakuterrarium.hosting.records import SECRET_HEADER, write_json
from kohakuterrarium.hosting.tunnel.openai.client import run_command, run_environment
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.utils.process.owned_child import run_owned


def ngrok_command(record) -> list[str]:
    command = [
        record.ngrok_bin,
        "http",
        f"http://127.0.0.1:{record.port}",
        "--url",
        record.public_origin,
        "--inspect=false",
        # What it says of its connection; no request is in it.
        "--log=stderr",
        "--log-format=json",
        "--log-level=info",
    ]
    if record.ngrok_config:
        command.extend(["--config", record.ngrok_config])
    return command


def cloudflare_environment(env: dict[str, str]) -> dict[str, str]:
    excluded = {
        "TUNNEL_TOKEN",
        "TUNNEL_TOKEN_FILE",
        "TUNNEL_CRED_CONTENTS",
        "TUNNEL_CRED_FILE",
        # KT reads in the usual log whether the program is connected.
        "TUNNEL_LOGLEVEL",
        "TUNNEL_LOG_OUTPUT",
        "TUNNEL_MANAGEMENT_OUTPUT",
    }
    return {key: value for key, value in env.items() if key.upper() not in excluded}


def cloudflare_command(record, config_path: Path) -> list[str]:
    write_json(
        config_path,
        {
            "tunnel": record.cloudflare_tunnel_id,
            "credentials-file": record.cloudflare_credentials,
            "ingress": [
                {
                    "hostname": urlsplit(record.public_origin).hostname,
                    "service": f"http://127.0.0.1:{record.port}",
                },
                {"service": "http_status:404"},
            ],
        },
    )
    return [
        record.cloudflared_bin,
        "tunnel",
        "--no-autoupdate",
        "--config",
        str(config_path),
        "run",
        record.cloudflare_tunnel_id,
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home-dir", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    store = EndpointStore(args.home_dir)
    record = store.load_active(args.run_id)
    if record.tunnel == "external":
        raise ValueError("External entry points have no owned tunnel process")
    env = dict(os.environ)
    stage = "configuration"
    try:
        if record.tunnel == "ngrok":
            for key in list(env):
                if key.upper() in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}:
                    env.pop(key)
            command = ngrok_command(record)
        elif record.tunnel == "openai":
            url = f"http://127.0.0.1:{record.port}/mcp"
            env = run_environment(env, url, (SECRET_HEADER, record.secret))
            command = run_command(
                record.tunnel_client_bin,
                record.openai_tunnel_id,
                record.openai_key_file,
                store.openai_url_path,
            )
        else:
            env = cloudflare_environment(env)
            command = cloudflare_command(record, store.directory / "cloudflared.json")
        stage = "process"
        return run_owned(command, sys.stdin.buffer, env=env)
    except OSError as exc:
        sys.stderr.write(
            f"Owned {record.tunnel} tunnel {stage} failed: {type(exc).__name__} "
            f"(errno={exc.errno})\n"
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
