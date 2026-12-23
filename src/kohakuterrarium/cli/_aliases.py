"""``kt host`` / ``kt client`` aliases — short names for the lab roles.

The framework's canonical commands are ``kt serve start --mode lab-host``
and ``kt lab-client``.  Operators and the deployment docs use the
shorter ``kt host`` / ``kt client`` forms; this module
hands them to the canonical CLIs.
"""

import argparse

from kohakuterrarium.cli.lab_client import lab_client_cli
from kohakuterrarium.cli.serve import serve_cli


def dispatch_host_alias(args: argparse.Namespace) -> int:
    """Translate ``kt host`` Namespace -> ``kt serve start --mode lab-host`` call."""
    serve_args = argparse.Namespace(
        serve_command="start",
        host=args.host,
        port=args.port,
        dev=getattr(args, "dev", False),
        log_level=args.log_level,
        mode="lab-host",
        lab_bind=args.lab_bind,
        lab_token=args.lab_token or "",
        home_dir=getattr(args, "home_dir", ""),
        foreground=True,
    )
    return serve_cli(serve_args)


def dispatch_client_alias(args: argparse.Namespace) -> int:
    """Translate ``kt client`` Namespace -> ``kt lab-client`` call."""
    client_args = argparse.Namespace(
        host=args.host,
        token=args.token,
        name=args.name,
        log_level=args.log_level,
        heartbeat_interval=args.heartbeat_interval,
        home_dir=getattr(args, "home_dir", ""),
        session_dir=getattr(args, "session_dir", ""),
    )
    return lab_client_cli(client_args)


__all__ = [
    "dispatch_host_alias",
    "dispatch_client_alias",
]
