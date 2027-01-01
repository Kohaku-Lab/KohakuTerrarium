"""Write the winget manifests of one release, ready for ``winget validate``.

* ``KohakuLab.KohakuTerrarium``: the desktop app, from its setup .exe
* ``KohakuLab.kt``: the terminal commands, from ``packaging/terminal/build_setup.py``

Both install for one user without administrator rights, and update themselves.

Writes ``<out>/<id>/<version>/`` with three files for each package.

Usage::

    python packaging/winget/write_manifests.py --version 3.0.0 --assets release/ \\
        --base-url https://github.com/<repo>/releases/download/v3.0.0 --out winget/
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = "1.28.0"
SITE = "https://terrarium.kohaku-lab.org"
REPOSITORY = "https://github.com/Kohaku-Lab/KohakuTerrarium"

LOCALE = {
    "PackageLocale": "en-US",
    "Publisher": "Kohaku-Lab",
    "PublisherUrl": "https://github.com/Kohaku-Lab",
    "PublisherSupportUrl": f"{REPOSITORY}/issues",
    "PrivacyUrl": f"{SITE}/en/privacy",
    "License": "KohakuTerrarium License 1.0",
    "LicenseUrl": f"{REPOSITORY}/blob/main/LICENSE",
    "Tags": ["agent", "ai", "llm", "multi-agent"],
}


def listed(name: str, shown: str, version: str) -> list[dict]:
    """The entry in the list of apps; its version only where winget has another one."""
    return [
        {"DisplayName": name} | ({} if shown == version else {"DisplayVersion": shown})
    ]


def desktop(version: str) -> tuple[str, dict, dict]:
    """The setup file, what is installed and how it is described."""
    core = re.match(r"\d+\.\d+\.\d+", version)[0]
    installer = {
        "InstallerType": "nullsoft",
        "Scope": "user",
        "UpgradeBehavior": "install",
        "ProductCode": "KohakuTerrarium",
        "AppsAndFeaturesEntries": listed("KohakuTerrarium", core, version),
    }
    words = {
        "PackageName": "KohakuTerrarium",
        "ShortDescription": "Build and run teams of AI agents in a desktop app.",
    }
    return f"KohakuTerrarium_{core}_x64-setup.exe", installer, words


def terminal(version: str) -> tuple[str, dict, dict]:
    name = "KohakuTerrarium for the terminal"
    installer = {
        "InstallerType": "nullsoft",
        "Scope": "user",
        "UpgradeBehavior": "install",
        # KEY in src/kohakuterrarium/launcher/listing.py
        "ProductCode": "KohakuTerrarium-terminal",
        "Commands": ["kt", "kt-ui", "kt-cli", "kt-tui", "kt-link"],
        "AppsAndFeaturesEntries": listed(name, version, version),
    }
    words = {
        "PackageName": name,
        "Moniker": "kt",
        "ShortDescription": "Build and run teams of AI agents in the terminal and as a server.",
    }
    return f"kt-{version}-win-x64-setup.exe", installer, words


PACKAGES = {"KohakuLab.KohakuTerrarium": desktop, "KohakuLab.kt": terminal}


def yaml(value: object, indent: str = "") -> str:
    """``value`` as YAML; every text is written in JSON's quotes, which YAML reads."""
    lines = []
    for key, item in value.items():
        if isinstance(item, dict):
            lines.append(f"{indent}{key}:\n{yaml(item, indent + '  ')}")
        elif isinstance(item, list):
            lines.append(f"{indent}{key}:\n")
            for entry in item:
                if isinstance(entry, dict):
                    inner = yaml(entry, indent + "  ")
                    lines.append(f"{indent}- {inner[len(indent) + 2:]}")
                else:
                    lines.append(f"{indent}- {json.dumps(entry)}\n")
        else:
            lines.append(f"{indent}{key}: {json.dumps(item)}\n")
    return "".join(lines)


def write(args: argparse.Namespace, package: str) -> Path:
    file, installer, words = PACKAGES[package](args.version)
    digest = hashlib.sha256((args.assets / file).read_bytes()).hexdigest().upper()
    source = {
        "Architecture": "x64",
        "InstallerUrl": f"{args.base_url}/{file}",
        "InstallerSha256": digest,
    }
    notes = {"PackageUrl": SITE, "ReleaseNotesUrl": args.notes_url}
    folder = args.out / package / args.version
    folder.mkdir(parents=True, exist_ok=True)
    for name, kind, body in (
        ("", "version", {"DefaultLocale": "en-US"}),
        (".installer", "installer", {**installer, "Installers": [source]}),
        (".locale.en-US", "defaultLocale", {**LOCALE, **words, **notes}),
    ):
        head = {"PackageIdentifier": package, "PackageVersion": args.version}
        tail = {"ManifestType": kind, "ManifestVersion": SCHEMA}
        body = {key: item for key, item in body.items() if item}
        text = yaml({**head, **body, **tail})
        (folder / f"{package}{name}.yaml").write_text(
            "# yaml-language-server: $schema=https://aka.ms/winget-manifest."
            f"{kind}.{SCHEMA}.schema.json\n{text}",
            encoding="utf-8",
        )
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--notes-url", default="")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    for package in PACKAGES:
        print(write(args, package))
    return 0


if __name__ == "__main__":
    sys.exit(main())
