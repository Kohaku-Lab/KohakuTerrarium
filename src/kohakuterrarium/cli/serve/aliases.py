"""``kt host``: the short name of ``kt serve start --mode lab-host --foreground``."""

import argparse

from kohakuterrarium.cli.serve.serve import serve_cli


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


__all__ = [
    "dispatch_host_alias",
]
