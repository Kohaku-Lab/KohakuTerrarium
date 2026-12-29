"""Puts the delays into every Python process of a slow run."""

import os

if os.environ.get("KT_SLOW_DELAYS"):
    import kt_delays

    kt_delays.install()
