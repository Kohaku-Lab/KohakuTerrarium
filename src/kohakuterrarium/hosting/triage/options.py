"""What ``kt triage`` can be told."""

import argparse

from kohakuterrarium.hosting.triage.agents import AGENTS


def add_options(parser: argparse.ArgumentParser) -> None:
    """Add the options that need no part of KT but this one."""
    parser.add_argument(
        "--agent",
        choices=[name for agent in AGENTS for name in agent.names],
        help="The agent to start (default: the one that is installed; of several, KT asks)",
    )
    parser.add_argument(
        "--model", help="The model the agent uses (default: the one it uses anyway)"
    )


__all__ = ["add_options"]
