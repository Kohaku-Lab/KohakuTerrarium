"""Write the one-line installers of a channel: without an option they install from it.

Usage::

    python packaging/terminal/for_channel.py beta --out installers/beta
"""

import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULTS = {
    "install.sh": 'channel="${KT_CHANNEL:-stable}"',
    "install.ps1": 'if ($env:KT_CHANNEL) { $env:KT_CHANNEL } else { "stable" }',
}


def write(channel: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, default in DEFAULTS.items():
        text = (HERE / name).read_bytes().decode("utf-8")
        if text.count(default) != 1:
            raise SystemExit(f"{name} does not choose its channel as expected")
        own = default.replace("stable", channel)
        (out / name).write_bytes(text.replace(default, own).encode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("channel", choices=("stable", "beta", "nightly"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    write(args.channel, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
