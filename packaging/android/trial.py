"""Make the Android app a trial: an app of its own beside the KT that is installed.

    python packaging/android/trial.py name   before ``briefcase create android``
    python packaging/android/trial.py sign   after ``briefcase package android -p apk``

A trial has another id, name and link scheme, so it neither replaces KT nor sees its
data, a version code of its own, higher than that of every trial before it, and an icon
on green. ``sign`` is for a build without the key of the release: the key is made for
this one build and then gone, so such a trial installs over no other one.
"""

import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORDS = "packaging/android/template/app/src/main/res/values*/kohaku_words.xml"
GROUND = "packaging/android/template/app/src/main/res/drawable/kt_icon_ground.xml"
NAME = "KT 測試"
# The figure of KT on green, where KT itself has amber: from top to bottom.
GREEN = ("#0FB089", "#024A39")
# What of pyproject.toml makes an app this one and not another.
CHANGES = {
    r'^bundle = "com\.kohaku\.terrarium"$': 'bundle = "org.kohaku.kttrial"',
    r'^formal_name = "KohakuTerrarium"$': f'formal_name = "{NAME}"',
    r'android:scheme="ktconnect"': 'android:scheme="kttrial"',
}
VERSION_CODE = r'^version_code = "\d+"$'
# Programs start from 16 KB pages on newer phones; older ones take them too.
PAGE_KB = "16"


def rename(root: Path = ROOT) -> None:
    """Give the app of the tree at ``root`` the id, name, link scheme, version code and
    icon of a trial."""
    project = root / "pyproject.toml"
    text = project.read_text(encoding="utf-8")
    # The minute of the build. Android installs no lower one over a higher one, and
    # takes numbers up to 2,100,000,000.
    code = f'version_code = "{int(time.time()) // 60}"'
    for pattern, new in {**CHANGES, VERSION_CODE: code}.items():
        text, count = re.subn(pattern, new, text, flags=re.MULTILINE)
        if count != 1:
            raise SystemExit(f"pyproject.toml: {pattern} found {count} times, not once")
    files = {
        file: file.read_text(encoding="utf-8").replace("KohakuTerrarium", NAME)
        for file in root.glob(WORDS)
    }
    if not files:
        raise SystemExit(f"nothing at {WORDS}")
    ground = files[root / GROUND] = (root / GROUND).read_text(encoding="utf-8")
    colours = re.findall(r"#[0-9A-F]{6}", ground)
    if len(colours) != len(GREEN):
        raise SystemExit(f"{GROUND}: {len(colours)} colours, not {len(GREEN)}")
    for amber, green in zip(colours, GREEN):
        files[root / GROUND] = files[root / GROUND].replace(amber, green)
    for file, words in {project: text, **files}.items():
        file.write_text(words, encoding="utf-8", newline="\n")


def sign() -> None:
    """Sign the one APK in ``dist/`` in its place, with a new key."""
    built = list((ROOT / "dist").glob("*.apk"))
    if len(built) != 1:
        raise SystemExit(f"dist/ has {len(built)} APKs, not one")
    tools = max(
        (Path(os.environ["ANDROID_HOME"]) / "build-tools").iterdir(),
        key=lambda folder: [int(part) for part in re.findall(r"\d+", folder.name)],
    )
    out = built[0]
    with tempfile.TemporaryDirectory() as folder:
        key, aligned = Path(folder) / "trial.jks", Path(folder) / "aligned.apk"
        env = {**os.environ, "TRIAL_PASS": secrets.token_hex(16)}

        def run(*command: str | Path) -> None:
            subprocess.run([str(part) for part in command], env=env, check=True)

        run(
            *("keytool", "-genkeypair", "-keystore", key, "-storepass:env"),
            *("TRIAL_PASS", "-alias", "trial", "-keyalg", "RSA", "-keysize", "2048"),
            *("-validity", "3650", "-dname", "CN=KT trial"),
        )
        run(tools / "zipalign", "-f", "-P", PAGE_KB, "4", out, aligned)
        run(
            *(tools / "apksigner", "sign", "--ks", key, "--ks-pass", "env:TRIAL_PASS"),
            *("--v4-signing-enabled", "false", "--out", out, aligned),
        )
        run(tools / "apksigner", "verify", "--print-certs", out)
    run(tools / "aapt2", "dump", "packagename", out)


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["name"]:
            rename()
        case ["sign"]:
            sign()
        case _:
            raise SystemExit(__doc__)
