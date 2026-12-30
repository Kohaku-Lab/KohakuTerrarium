"""``kt triage`` for an install that is not whole: it needs Python's own library only."""

import argparse
import os
from collections.abc import Sequence

from kohakuterrarium.hosting.triage.options import add_options
from kohakuterrarium.hosting.triage.triage import triage


def main(argv: Sequence[str], trouble: Sequence[str]) -> int:
    """Run ``kt triage`` with ``argv``; ``trouble`` is why the rest of KT does not start."""
    parser = argparse.ArgumentParser(prog="kt triage")
    add_options(parser)
    parser.add_argument("--home-dir", default="")
    args = parser.parse_args(argv)
    if args.home_dir:
        os.environ["KT_CONFIG_DIR"] = args.home_dir
    return triage(args.agent, args.model, trouble)


__all__ = ["main"]
