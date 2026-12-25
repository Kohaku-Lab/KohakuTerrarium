"""Signs a small app with a certificate made for this run, and leaves nothing of it.

It drives ``packaging/desktop/macos/signing.py`` as the release does, with the real tools of
macOS. Two things are not real, because they need an account of Apple's: the notary, which
is answered here, and that macOS trusts the certificate.

``--stay`` stops in the middle of signing, with the certificate and the key on the disk,
until somebody ends it: to try what is left after a job that was cut off.
"""

import argparse
import base64
import importlib.util
import json
import os
import plistlib
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from report import only_on_a_runner

REPOSITORY = Path(__file__).parents[2]
SIGNING = REPOSITORY / "packaging" / "desktop" / "macos" / "signing.py"
OPENSSL = "/usr/bin/openssl"
NAME = "Developer ID Application: Trial (ABCDE12345)"
REQUEST = f"""[req]
distinguished_name = name
x509_extensions = use
prompt = no
[name]
CN = {NAME}
[use]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
"""


def load_signing():
    spec = importlib.util.spec_from_file_location("signing", SIGNING)
    module = importlib.util.module_from_spec(spec)
    sys.modules["signing"] = module
    spec.loader.exec_module(module)
    return module


signing = load_signing()


def tool(*command: object) -> str:
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"{command[0]} ended with {done.returncode}: {done.stderr}")
    return done.stdout


def account() -> dict[str, str]:
    """Secrets of the form the release has, worth nothing."""
    with tempfile.TemporaryDirectory() as folder:
        request, key, pem, p12 = (Path(folder) / n for n in ("r", "k", "c", "p"))
        request.write_text(REQUEST)
        made = ("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2")
        tool(OPENSSL, *made, "-config", request, "-keyout", key, "-out", pem)
        packed = ("pkcs12", "-export", "-inkey", key, "-in", pem, "-out", p12)
        tool(OPENSSL, *packed, "-passout", "pass:trial")
        return {
            "APPLE_CERTIFICATE_P12": base64.b64encode(p12.read_bytes()).decode(),
            "APPLE_CERTIFICATE_PASSWORD": "trial",
            "APPLE_API_KEY_P8": key.read_text().strip(),
            "APPLE_API_KEY_ID": "TRIAL",
            "APPLE_API_ISSUER_ID": "trial",
        }


def small_app(folder: Path) -> Path:
    """An app with a program, a library and an interpreter, as signing.py expects them."""
    source = folder / "small.c"
    source.write_text("int main(void) { return 0; }\n")
    app = folder / "Small.app"
    main = app / "Contents" / "MacOS" / "small"
    python = app / "Contents" / "Resources" / "python" / "bin" / "python3"
    library = python.parents[1] / "lib" / "small.dylib"
    for path in (main, python, library):
        path.parent.mkdir(parents=True, exist_ok=True)
        tool("cc", source, "-o", path, *(["-dynamiclib"] if path == library else []))
    about = {"CFBundleExecutable": "small", "CFBundleIdentifier": "org.example.small"}
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(about))
    return app


def left() -> list[str]:
    """What there is of a certificate or a key, on the disk and in the list of keychains."""
    kinds = (signing.SIGNING, signing.NOTARY, signing.UPLOAD)
    scratch = Path(tempfile.gettempdir())
    found = [str(p) for kind in kinds for p in scratch.glob(f"{kind}*")]
    return found + [k for k in signing.listed_keychains(tool_run) if "kt-signing" in k]


def tool_run(command: list[str]) -> subprocess.CompletedProcess:
    """The real tools, but for the notary and the trust in the certificate."""
    if command[:2] == ["security", "find-identity"]:
        return signing.run_tool([word for word in command if word != "-v"])
    if command[:2] == ["xcrun", "stapler"]:
        return subprocess.CompletedProcess(command, 0, "", "")
    if command[:3] == ["xcrun", "notarytool", "submit"]:
        key = Path(command[command.index("--key") + 1])
        assert key.stat().st_mode & 0o777 == 0o600, "others can read the key"
        if "KT_TRIAL_STAY" in os.environ:
            print("in the middle of signing", flush=True)
            time.sleep(3600)
        answer = json.dumps({"id": "trial", "status": "Accepted"})
        return subprocess.CompletedProcess(command, 0, answer, "")
    return signing.run_tool(command)


def package(folder: Path) -> None:
    app, dmg = small_app(folder), folder / "out" / "small.dmg"
    command = ["package", "--app", str(app), "--dmg", str(dmg)]
    assert signing.main(command, run=tool_run) == 0
    for signed in (app, dmg):
        done = signing.run_tool(["codesign", "-dvv", str(signed)])
        assert f"Authority={NAME}" in done.stderr, done.stderr
        assert re.search("^Timestamp=", done.stderr, re.M), done.stderr


def cut_off() -> None:
    """A build that is killed in the middle leaves its keys, and ``clean`` takes them away."""
    command = [sys.executable, __file__, "--stay"]
    build = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
    for line in build.stdout:
        if "in the middle" in line:
            break
    build.send_signal(signal.SIGKILL)
    build.wait()
    before = left()
    assert len(before) >= 4, f"it left too little to say anything: {before}"
    signing.main(["clean"], run=tool_run)
    assert left() == [], left()
    print(f"[trial] cut off with {len(before)} things left, all of them removed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--stay", action="store_true")
    args = parser.parse_args()
    only_on_a_runner()
    os.environ.update(account())
    with tempfile.TemporaryDirectory() as folder:
        if args.stay:
            os.environ["KT_TRIAL_STAY"] = "1"
            package(Path(folder))
            return 1
        package(Path(folder))
    assert left() == [], left()
    print("[trial] signed with a throwaway certificate, and nothing is left of it")
    cut_off()
    return 0


if __name__ == "__main__":
    sys.exit(main())
