"""An empty app that proves to Google who holds the key of a package name.

    python packaging/android/registration.py build app.apk   before it is signed
    python packaging/android/registration.py check app.apk   after it

The Android Developer Console shows a snippet and takes an APK that has the package
name, the signature and that snippet in ``assets/adi-registration.properties``. The
package name is read from ``PACKAGE``, the snippet from ``SNIPPET``. It needs a JDK and
the build tools and a platform of the Android SDK in ``ANDROID_HOME``, nothing else.
"""

import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ASSET = "assets/adi-registration.properties"
# The certificate every released APK is signed with; it is public.
CERTIFICATE = "ceacfa31050d9715e5e18deca0e5f05891fb3f784ffcfa58e0e7e77902660e12"
MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}">
  <application android:label="KT registration" android:allowBackup="false" />
</manifest>
"""


def newest(folder: str) -> Path:
    """The newest of what the SDK has in ``folder``; a preview is older than its release."""
    found = {
        tuple(map(int, match[1].split("."))): one
        for one in (Path(os.environ["ANDROID_HOME"]) / folder).iterdir()
        if (match := re.fullmatch(r"(?:android-)?(\d+(?:\.\d+)*)", one.name))
    }
    if not found:
        raise SystemExit(f"the Android SDK has nothing in {folder}")
    return found[max(found)]


def run(*command: str | Path) -> str:
    return subprocess.run(
        [str(part) for part in command], check=True, stdout=subprocess.PIPE, text=True
    ).stdout


def asked() -> tuple[str, str]:
    """The package name and the snippet, without the blanks a copy brings along."""
    package, snippet = os.environ["PACKAGE"], os.environ["SNIPPET"].strip()
    if not re.fullmatch(r"[ -~]+", snippet):
        raise SystemExit("the snippet is empty or is not one line of plain characters")
    return package, snippet


def build(out: Path) -> None:
    """Write the app, not signed, to ``out``."""
    package, snippet = asked()
    tools, platform = newest("build-tools"), newest("platforms") / "android.jar"
    with tempfile.TemporaryDirectory() as made:
        folder = Path(made)
        manifest, source = folder / "AndroidManifest.xml", folder / "Empty.java"
        manifest.write_text(MANIFEST.format(package=package), encoding="utf-8")
        source.write_text("final class Empty {}\n", encoding="utf-8")
        asset = folder / ASSET
        asset.parent.mkdir()
        asset.write_bytes(snippet.encode())
        run("javac", "--release", "8", "-d", folder, source)
        run(
            *(tools / "d8", "--release", "--min-api", "26", "--lib", platform),
            *("--output", folder, folder / "Empty.class"),
        )
        run(
            *(tools / "aapt2", "link", "-I", platform, "--manifest", manifest),
            *("-A", asset.parent, "--min-sdk-version", "26"),
            *("--target-sdk-version", "35", "--version-code", "1"),
            *("--version-name", "1.0", "-o", out),
        )
        with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as apk:
            apk.write(folder / "classes.dex", "classes.dex")


def faults(badging: str, signers: str, held: bytes | None) -> list[str]:
    """What is wrong with an APK, by what ``aapt2`` and ``apksigner`` say of it and by
    what it holds as the snippet."""
    package, snippet = asked()
    name = re.search(r"^package: name='([^']*)'", badging, re.M)
    keys = set(re.findall(r"certificate SHA-256 digest: ([0-9a-f]{64})", signers))
    wrong = {
        f"its package name is not {package}": not name or name[1] != package,
        f"it is signed by {sorted(keys)}, not by {CERTIFICATE}": keys != {CERTIFICATE},
        f"{ASSET} does not hold the snippet": held != snippet.encode(),
        "it asks for permissions": "uses-permission" in badging,
        "it is a debug build": "application-debuggable" in badging,
    }
    return [fault for fault, is_so in wrong.items() if is_so]


def check(apk: Path) -> None:
    """End with an error unless ``apk`` is what the console asks for."""
    tools = newest("build-tools")
    with zipfile.ZipFile(apk) as held:
        snippet = held.read(ASSET) if ASSET in held.namelist() else None
    found = faults(
        run(tools / "aapt2", "dump", "badging", apk),
        run(tools / "apksigner", "verify", "--print-certs", apk),
        snippet,
    )
    if found:
        raise SystemExit("\n".join(found))
    print(f"{os.environ['PACKAGE']}, signed by {CERTIFICATE}, holds the snippet")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["build", out]:
            build(Path(out))
        case ["check", apk]:
            check(Path(apk))
        case _:
            raise SystemExit(__doc__)
