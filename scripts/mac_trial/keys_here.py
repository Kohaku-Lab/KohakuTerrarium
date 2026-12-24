"""Write down what the terminal it runs in sends for each key: ``keys_here.py LOG``."""

import os
import sys
import termios
import tty
from pathlib import Path

LOG = Path(sys.argv[1])

keyboard = sys.stdin.fileno()
before = termios.tcgetattr(keyboard)
tty.setraw(keyboard)
LOG.write_text("ready\n", encoding="utf-8")
try:
    while (came := os.read(keyboard, 64)) and came != b"q":
        with LOG.open("a", encoding="utf-8") as log:
            log.write(f"{came!r}\n")
finally:
    termios.tcsetattr(keyboard, termios.TCSADRAIN, before)
