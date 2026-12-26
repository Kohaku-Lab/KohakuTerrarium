"""Signs a small app with certificates made for this run, and leaves nothing of them.

It drives ``packaging/desktop/macos/signing.py`` as the release does, with the real tools of
macOS. Two things are not real, because they need an account of Apple's: the notary, which
is answered here, and that macOS trusts the certificate. It stands below an intermediate
and a root, as one of Apple's does; both are given to ``signing.py`` in the place of
Apple's intermediates, because this root is not one that macOS knows. Without them signing
must end at once, and say why.

``--stay`` stops in the middle of signing, with the certificate and the key on the disk,
until somebody ends it: to try what is left after a job that was cut off.

``--late <folder>`` is for a run on GitHub in two attempts: in the first Apple does not
answer, in the second it does, and signing must go on with what the first one kept.
"""

import argparse
import base64
import hashlib
import importlib.util
import json
import os
import plistlib
import re
import shutil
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
# The kinds of files that went to the notary.
SENT: list[str] = []
NAME = "Developer ID Application: Trial (ABCDE12345)"
REQUEST = """[req]
distinguished_name = name
prompt = no
[name]
CN = {name}
OU = {unit}
[above]
basicConstraints = critical, CA:true
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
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


def issue(folder: Path, name: str, common: str, above: str, use: str) -> None:
    """Write ``name.key`` and ``name.pem``, signed by ``above``, or by itself without one."""
    request, key, asked = (folder / f"{name}.{end}" for end in ("cnf", "key", "csr"))
    request.write_text(REQUEST.format(name=common, unit=name))
    new = ("req", "-new", "-newkey", "rsa:2048", "-nodes")
    tool(OPENSSL, *new, "-config", request, "-keyout", key, "-out", asked)
    by = ("-signkey", key)
    if above:
        by = ("-CA", folder / f"{above}.pem", "-CAkey", folder / f"{above}.key")
        # By name, or it goes beside the folder whose name has the first dot in the path.
        by += ("-CAserial", folder / "serial", "-CAcreateserial")
    signed = ("x509", "-req", "-days", "2", "-in", asked, *by, "-extfile", request)
    tool(OPENSSL, *signed, "-extensions", use, "-out", folder / f"{name}.pem")


def account(folder: Path) -> dict[str, str]:
    """Secrets of the form the release has, worth nothing; the chain stays in ``folder``."""
    issue(folder, "root", "Trial Root", "", "above")
    issue(folder, "intermediate", "Trial Intermediate", "root", "above")
    issue(folder, "leaf", NAME, "intermediate", "use")
    key, pem, p12 = (folder / name for name in ("leaf.key", "leaf.pem", "leaf.p12"))
    packed = ("pkcs12", "-export", "-inkey", key, "-in", pem, "-out", p12)
    tool(OPENSSL, *packed, "-passout", "pass:trial")
    signing.INTERMEDIATES = {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (folder / "intermediate.pem", folder / "root.pem")
    }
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
    if command[:2] == ["xcrun", "notarytool"]:
        key = Path(command[command.index("--key") + 1])
        assert key.stat().st_mode & 0o777 == 0o600, "others can read the key"
        answer = {"id": f"trial of {Path(command[3]).name}"}
        if command[2] == "submit":
            SENT.append(Path(command[3]).suffix)
        elif "KT_TRIAL_STAY" in os.environ:
            print("in the middle of signing", flush=True)
            time.sleep(3600)
        elif os.environ.get("KT_TRIAL_LATE", "none") in command[3]:
            return subprocess.CompletedProcess(command, 1, "", "Timeout was reached")
        else:
            answer["status"] = "Accepted"
        return subprocess.CompletedProcess(command, 0, json.dumps(answer), "")
    return signing.run_tool(command)


def package(folder: Path, *options: object, built: bool = True) -> None:
    app, dmg = folder / "Small.app", folder / "out" / "small.dmg"
    if built:
        small_app(folder)
    command = ["package", "--app", str(app), "--dmg", str(dmg), *map(str, options)]
    assert signing.main(command, run=tool_run) == 0
    for signed in (app, dmg):
        done = signing.run_tool(["codesign", "-dvv", str(signed)])
        assert f"Authority={NAME}" in done.stderr, done.stderr
        assert re.search("^Timestamp=", done.stderr, re.M), done.stderr


def without_the_intermediate(folder: Path) -> None:
    """What a new Mac has: signing ends before the first file, and says what is missing."""
    chain = signing.INTERMEDIATES
    for given in ({}, dict(list(chain.items())[1:])):
        signing.INTERMEDIATES = given
        try:
            package(folder)
        except signing.SigningError as error:
            assert "nothing was signed" in str(error), error
            assert "Trial Intermediate" in str(error), error
        else:
            raise AssertionError("it signed without the certificate above its own")
        assert left() == [], left()
    signing.INTERMEDIATES = chain
    print("[trial] without the intermediate nothing is signed, and the reason is named")


def late(folder: Path, kept: Path, which: str) -> None:
    """Apple does not answer for one of the two files; what was sent is kept."""
    os.environ["KT_TRIAL_LATE"] = which
    try:
        package(folder, "--waiting", kept, "--minutes", 0)
    except signing.SigningError as error:
        assert "not answered" in str(error) and "trial of" in str(error), error
    else:
        raise AssertionError("it did not wait for Apple")
    finally:
        del os.environ["KT_TRIAL_LATE"]


def goes_on(folder: Path, kept: Path) -> None:
    """The app and the image that wait are finished, without the app that was built."""
    shutil.rmtree(folder / "Small.app", ignore_errors=True)
    shutil.rmtree(folder / "out", ignore_errors=True)
    package(folder, "--waiting", kept, built=False)
    tool("codesign", "--verify", "--deep", "--strict", folder / "Small.app")


def a_late_answer(folder: Path) -> None:
    for which, sent in ((".zip", [".zip", ".dmg"]), (".dmg", [".zip", ".dmg"])):
        SENT.clear()
        kept = folder / "at-apple"
        late(folder, kept, which)
        goes_on(folder, kept)
        assert SENT == sent, f"sent to Apple: {SENT}"
        assert left() == [], left()
    print("[trial] an answer of Apple's that came late cost no second submission")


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
    # The keychain, its place in the list, and the key.
    assert len(before) == 3, f"it left too little to say anything: {before}"
    signing.main(["clean"], run=tool_run)
    assert left() == [], left()
    print(f"[trial] cut off with {len(before)} things left, all of them removed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--stay", action="store_true")
    parser.add_argument("--late", type=Path)
    args = parser.parse_args()
    only_on_a_runner()
    listed = signing.listed_keychains(tool_run)
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(account(Path(folder)))
        if args.stay:
            os.environ["KT_TRIAL_STAY"] = "1"
            package(Path(folder))
            return 1
        if args.late and not (args.late / "app.zip").is_file():
            late(Path(folder), args.late, ".zip")
            print("[trial] Apple has not answered; re-run this job")
            return 1
        if args.late:
            goes_on(Path(folder), args.late)
            assert SENT == [".dmg"], f"sent to Apple: {SENT}"
            print("[trial] the second attempt went on with the app of the first")
            return 0
        package(Path(folder))
        assert left() == [], left()
        print("[trial] signed with a throwaway certificate, and nothing is left of it")
        without_the_intermediate(Path(folder))
        a_late_answer(Path(folder))
    cut_off()
    assert signing.listed_keychains(tool_run) == listed, "the list of keychains changed"
    return 0


if __name__ == "__main__":
    sys.exit(main())
