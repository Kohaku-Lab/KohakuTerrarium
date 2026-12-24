"""Fill the formula ``kt`` and the cask ``kohakuterrarium`` for one release.

Writes ``Formula/kt.rb`` and ``Casks/kohakuterrarium.rb`` into ``--out``, a checkout of
the tap ``Kohaku-Lab/homebrew-tap``.

Usage::

    python packaging/homebrew/write_tap.py --version 3.0.0 --assets release/ \\
        --base-url https://github.com/<repo>/releases/download/v3.0.0 --out homebrew-tap/
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent / "templates"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    core = re.match(r"\d+\.\d+\.\d+", args.version)[0]  # what the .dmg is named after
    files = {
        "kt": f"kt-{args.version}-macos-arm64.tar.gz",
        "dmg": f"KohakuTerrarium_{core}_aarch64.dmg",
    }
    values = {"version": args.version}
    for kind, file in files.items():
        data = (args.assets / file).read_bytes()
        values[f"{kind}_sha256"] = hashlib.sha256(data).hexdigest()
        values[f"{kind}_url"] = f"{args.base_url}/{file}"
    # brew reads the version of a formula from its address, a cask takes it the other way
    values["dmg_url"] = values["dmg_url"].replace(args.version, "#{version}")
    for template in sorted(TEMPLATES.rglob("*.rb")):
        text = template.read_text(encoding="utf-8")
        for name, value in values.items():
            text = text.replace("{{" + name + "}}", value)
        target = args.out / template.relative_to(TEMPLATES)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
        print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
