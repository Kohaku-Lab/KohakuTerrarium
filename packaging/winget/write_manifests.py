"""Write the winget manifests of one release, ready for ``winget validate``.

``KohakuLab.KohakuTerrarium``  the desktop app, from the setup .exe: it installs for one
                               user without administrator rights, and ``/WINGET`` lets it
                               note that winget updates it (``nsis-hooks.nsh``)
``KohakuLab.kt``               the terminal commands, from ``packaging/terminal/build_portable.py``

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

SCHEMA = "1.10.0"
SITE = "https://terrarium.kohaku-lab.org"
REPOSITORY = "https://github.com/Kohaku-Lab/KohakuTerrarium"

LOCALE = {
    "PackageLocale": "en-US",
    "Publisher": "Kohaku-Lab",
    "PublisherUrl": "https://github.com/Kohaku-Lab",
    "PublisherSupportUrl": f"{REPOSITORY}/issues",
    "License": "KohakuTerrarium License 1.0",
    "LicenseUrl": f"{REPOSITORY}/blob/main/LICENSE",
    "Tags": ["agent", "ai", "llm", "multi-agent"],
}


def desktop(version: str) -> tuple[str, dict, dict]:
    """The setup file, what is installed and how it is described."""
    core = re.match(r"\d+\.\d+\.\d+", version)[0]
    installer = {
        "InstallerType": "nullsoft",
        "Scope": "user",
        "InstallerSwitches": {"Custom": "/WINGET"},
        "UpgradeBehavior": "install",
        "ProductCode": "KohakuTerrarium",
        "AppsAndFeaturesEntries": [
            {"DisplayName": "KohakuTerrarium", "DisplayVersion": core}
        ],
    }
    words = {
        "PackageName": "KohakuTerrarium",
        "ShortDescription": "Build and run teams of AI agents in a desktop app.",
    }
    return f"KohakuTerrarium_{core}_x64-setup.exe", installer, words


def terminal(version: str) -> tuple[str, dict, dict]:
    installer = {
        "InstallerType": "zip",
        "NestedInstallerType": "portable",
        "ArchiveBinariesDependOnPath": True,
        "NestedInstallerFiles": [
            {"RelativeFilePath": f"{name}.exe", "PortableCommandAlias": name}
            for name in ("kt", "kt-ui", "kt-cli", "kt-tui", "kt-link")
        ],
    }
    words = {
        "PackageName": "KohakuTerrarium for the terminal",
        "Moniker": "kt",
        "ShortDescription": "Build and run teams of AI agents in the terminal and as a server.",
    }
    return f"kt-{version}-win-x64.zip", installer, words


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


def write(identifier: str, args: argparse.Namespace) -> Path:
    file, installer, words = PACKAGES[identifier](args.version)
    digest = hashlib.sha256((args.assets / file).read_bytes()).hexdigest().upper()
    source = {
        "Architecture": "x64",
        "InstallerUrl": f"{args.base_url}/{file}",
        "InstallerSha256": digest,
    }
    notes = {"PackageUrl": SITE, "ReleaseNotesUrl": args.notes_url}
    folder = args.out / identifier / args.version
    folder.mkdir(parents=True, exist_ok=True)
    for name, kind, body in (
        ("", "version", {"DefaultLocale": "en-US"}),
        (".installer", "installer", {**installer, "Installers": [source]}),
        (".locale.en-US", "defaultLocale", {**LOCALE, **words, **notes}),
    ):
        head = {"PackageIdentifier": identifier, "PackageVersion": args.version}
        tail = {"ManifestType": kind, "ManifestVersion": SCHEMA}
        body = {key: item for key, item in body.items() if item}
        text = yaml({**head, **body, **tail})
        (folder / f"{identifier}{name}.yaml").write_text(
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
    for identifier in PACKAGES:
        print(write(identifier, args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
