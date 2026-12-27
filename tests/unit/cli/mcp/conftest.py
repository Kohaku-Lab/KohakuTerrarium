"""``kt mcp-serve`` as it is typed, in the process of the test."""

import argparse
from pathlib import Path

from kohakuterrarium.cli.mcp.serve import mcp_serve_cli
from kohakuterrarium.cli.parser.mcp import add_mcp_serve_subparser


def mcp_serve(home: Path, *words: str) -> int:
    """Run ``kt mcp-serve *words`` for the endpoint of the folder ``home``."""
    parser = argparse.ArgumentParser()
    add_mcp_serve_subparser(parser.add_subparsers())
    line = ["mcp-serve", *words, "--home-dir", str(home)]
    return mcp_serve_cli(parser.parse_args(line))
