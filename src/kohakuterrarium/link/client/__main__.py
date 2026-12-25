"""Runs ``kt-link``, also when only the path of this file is known."""

import sys

from kohakuterrarium.link.client.command_line import main

if __name__ == "__main__":
    sys.exit(main())
