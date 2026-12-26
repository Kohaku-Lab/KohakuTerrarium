"""Sign, package and notarize the macOS app.

The environment decides. With the certificate and one way to reach Apple's notary
service set, everything is signed with the Developer ID certificate and notarized;
with none of it set, the app is signed ad hoc and not notarized. A part of it is an
error that names what is missing.

``APPLE_CERTIFICATE_P12``       the certificate with its private key, base64
``APPLE_CERTIFICATE_PASSWORD``  the password of that file

``APPLE_API_KEY_P8``            an App Store Connect team key, the text of the file
``APPLE_API_KEY_ID``            its Key ID
``APPLE_API_ISSUER_ID``         its Issuer ID

``APPLE_ID``, ``APPLE_APP_PASSWORD``, ``APPLE_TEAM_ID`` replace the three above.

Usage::

    python signing.py check
    python signing.py tree <directory>
    python signing.py package --app <app> --dmg <file to write>
        [--waiting <directory>] [--minutes <for Apple>]
    python signing.py verify <app> [--notarized]
    python signing.py harden <app>
    python signing.py clean
"""

import argparse
import base64
import binascii
import hashlib
import json
import os
import plistlib
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

try:
    import pwd
except ImportError:  # Windows, where the tests drive a model of the Mac's tools
    pwd = None

HERE = Path(__file__).resolve().parent
APP_ENTITLEMENTS = HERE / "app.entitlements"
PYTHON_ENTITLEMENTS = HERE / "python.entitlements"
APP_ID = "com.kohaku.terrarium"
PYTHON_BIN = Path("Contents", "Resources", "python", "bin")

CERTIFICATE_KIND = "Developer ID Application"
# Apple's certificates between a Developer ID and Apple's root, which macOS has itself, from
# https://www.apple.com/certificateauthority/ with their SHA-256. A new Mac does not have them.
INTERMEDIATES = {
    HERE
    / "apple/DeveloperIDCA.cer": "7afc9d01a62f03a2de9637936d4afe68090d2de18d03f29c88cfb0b1ba63587f",
    HERE
    / "apple/DeveloperIDG2CA.cer": "f16cd3c54c7f83cea4bf1a3e6a0819c8aaa8e4a1528fd144715f350643d2df3a",
}
CERTIFICATE = ("APPLE_CERTIFICATE_P12", "APPLE_CERTIFICATE_PASSWORD")
API_KEY = ("APPLE_API_KEY_P8", "APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID")
APPLE_ACCOUNT = ("APPLE_ID", "APPLE_APP_PASSWORD", "APPLE_TEAM_ID")

RENEW_WITHIN = 30 * 24 * 3600
# For the app and the image together, and between two questions after a lost connection.
NOTARY_MINUTES = 120
PAUSE = 60
BATCH = 40

# The temporary folders for the certificate and its keychain, the key, and the upload.
SIGNING, NOTARY, UPLOAD = "kt-signing-", "kt-notary-", "kt-notarize-"

Run = Callable[[list[str]], subprocess.CompletedProcess]


class SigningError(Exception):
    pass


def run_tool(command: list[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if command[0] in ("security", "codesign"):
        # The service of macOS that looks for the chain of a certificate reads the list of
        # keychains in the home of the account, also where HOME names another folder.
        env["HOME"] = pwd.getpwuid(os.getuid()).pw_dir
    return subprocess.run(command, capture_output=True, text=True, env=env)


def checked(run: Run, command: list[str], doing: str) -> str:
    """Run ``command`` and return its output; an error names ``doing``, never the arguments."""
    done = run(command)
    if done.returncode != 0:
        said = f"{done.stdout or ''}\n{done.stderr or ''}".strip()
        raise SigningError(f"{doing} failed ({done.returncode})\n{said}")
    return done.stdout or ""


def retried(
    run: Run, command: list[str], doing: str, when: str = "", pause: float = 20
) -> str:
    """Like ``checked``, trying again while Apple's servers do not answer.

    ``when`` limits the further tries to errors that contain it.
    """
    for attempt in range(1, 5):
        try:
            return checked(run, command, doing)
        except SigningError as error:
            if attempt == 4 or when.lower() not in str(error).lower():
                raise
            time.sleep(pause * attempt)
    raise AssertionError("unreachable")


# What the environment asks for


@dataclass(frozen=True)
class Account:
    """What signing with the owner's Apple Developer account needs."""

    certificate: bytes
    password: str
    notary: dict[str, str]


def read_account(env: Mapping[str, str]) -> Account | None:
    """The account the environment names, or ``None`` when it names nothing at all."""
    given = {
        name: env[name].strip()
        for name in (*CERTIFICATE, *API_KEY, *APPLE_ACCOUNT)
        if env.get(name, "").strip()
    }
    if not given:
        return None
    missing = [name for name in CERTIFICATE if name not in given]
    ways = [way for way in (API_KEY, APPLE_ACCOUNT) if all(n in given for n in way)]
    if not ways:
        started = max(
            (API_KEY, APPLE_ACCOUNT), key=lambda way: sum(n in given for n in way)
        )
        missing += [name for name in started if name not in given]
    if missing:
        raise SigningError(
            f"signing is only partly set up; these secrets are missing: {', '.join(missing)}"
        )
    try:
        certificate = base64.b64decode(
            "".join(given[CERTIFICATE[0]].split()), validate=True
        )
    except binascii.Error as error:
        raise SigningError(f"{CERTIFICATE[0]} is not base64: {error}") from error
    return Account(
        certificate, given[CERTIFICATE[1]], {name: given[name] for name in ways[0]}
    )


# Mach-O files

THIN = (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe")
FAT = {b"\xca\xfe\xba\xbe": ">I", b"\xca\xfe\xba\xbf": ">Q"}
MH_EXECUTE = 2
MOST_SLICES = 16


def mach_o_type(path: Path) -> int | None:
    """The Mach-O file type of ``path`` (``MH_EXECUTE``, a library ...), ``None`` for others."""
    with path.open("rb") as file:
        magic = file.read(4)
        if magic in FAT:
            count = struct.unpack(">I", file.read(4).ljust(4, b"\0"))[0]
            # Java class files share the magic number; their count is a version.
            if not 0 < count <= MOST_SLICES:
                return None
            wide = FAT[magic]
            file.seek(8 + 8)
            field = file.read(struct.calcsize(wide))
            if len(field) < struct.calcsize(wide):
                return None
            file.seek(struct.unpack(wide, field)[0])
            magic = file.read(4)
        if magic not in THIN:
            return None
        file.read(8)
        kind = file.read(4)
    return struct.unpack("<I", kind)[0] if len(kind) == 4 else None


def mach_o_files(root: Path) -> tuple[list[Path], list[Path]]:
    """``(libraries, executables)`` under ``root``, by content: names and modes do not matter."""
    libraries, executables = [], []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        kind = mach_o_type(path)
        if kind is not None:
            (executables if kind == MH_EXECUTE else libraries).append(path)
    return libraries, executables


# Signing


@dataclass(frozen=True)
class Signer:
    """Signs with one identity; ``hardened`` adds the hardened runtime and entitlements."""

    run: Run
    identity: str = "-"
    keychain: Path | None = None
    hardened: bool = False

    def sign(
        self,
        paths: list[Path],
        *,
        executable: bool = False,
        entitlements: Path | None = None,
        identifier: str = "",
    ) -> None:
        command = ["codesign", "--force", "--sign", self.identity]
        if self.keychain:
            command += ["--keychain", str(self.keychain), "--timestamp"]
        else:
            command += ["--timestamp=none"]
        if identifier:
            command += ["--identifier", identifier]
        if executable and self.hardened:
            command += ["--options", "runtime"]
            if entitlements:
                command += ["--entitlements", str(entitlements)]
        for start in range(0, len(paths), BATCH):
            batch = [str(path) for path in paths[start : start + BATCH]]
            retried(self.run, command + batch, f"signing {batch[0]}", when="timestamp")


def sign_libraries(signer: Signer, root: Path) -> int:
    """Sign every Mach-O file of a release tree; return how many there are."""
    libraries, executables = mach_o_files(root)
    signer.sign(libraries)
    signer.sign(executables, executable=True)
    return len(libraries) + len(executables)


def sign_app(signer: Signer, app: Path) -> None:
    """Sign the app from the inside out: libraries, programs, then the bundle."""
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    main = app / "Contents" / "MacOS" / info["CFBundleExecutable"]
    libraries, executables = mach_o_files(app)
    interpreters = [path for path in executables if path.parent == app / PYTHON_BIN]
    if not interpreters:
        raise SigningError(f"no interpreter in {app / PYTHON_BIN}")
    others = [path for path in executables if path not in (main, *interpreters)]
    signer.sign(libraries)
    signer.sign(others, executable=True)
    signer.sign(
        interpreters,
        executable=True,
        entitlements=PYTHON_ENTITLEMENTS,
        identifier=f"{APP_ID}.python",
    )
    signer.sign([app], executable=True, entitlements=APP_ENTITLEMENTS)
    check_seal(signer.run, app)
    print(
        f"[signing] signed {len(libraries)} libraries, {len(executables)} programs "
        "and the app"
    )


def check_seal(run: Run, app: Path) -> None:
    """Fail when a file in the app is unsigned, or was changed or added after signing."""
    checked(
        run,
        ["codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app)],
        "checking the signature of the app",
    )


# The certificate


def find_identity(run: Run, keychain: Path) -> str:
    """The hash of the Developer ID Application certificate in ``keychain``."""

    def listed(*options: str) -> list[tuple[str, str]]:
        said = checked(
            run,
            ["security", "find-identity", *options, "-p", "codesigning", str(keychain)],
            "looking for the certificate",
        )
        return re.findall(r'\)\s+([0-9A-F]{40})\s+"([^"]+)"', said)

    for digest, name in listed("-v"):
        if name.startswith(CERTIFICATE_KIND):
            return digest
    kinds = sorted({name.split(":")[0] for _, name in listed()})
    if CERTIFICATE_KIND in kinds:
        raise SigningError(
            f"macOS does not accept the {CERTIFICATE_KIND} certificate: it has expired, was "
            "revoked, or was not issued by the G2 Sub-CA"
        )
    raise SigningError(
        f"{CERTIFICATE[0]} holds no {CERTIFICATE_KIND} certificate with its private key "
        f"(found: {', '.join(kinds) or 'none'})"
    )


def import_intermediates(run: Run, keychain: Path) -> None:
    """Put Apple's intermediate certificates beside ours, before a file that may hold them too."""
    for path, digest in INTERMEDIATES.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SigningError(
                f"{path.name} is not the certificate that Apple published"
            )
        checked(
            run,
            ["security", "import", str(path), "-k", str(keychain)],
            f"importing {path.name}",
        )


def try_to_sign(signer: Signer, scratch: Path) -> None:
    """Sign a small file before anything else, so that what is missing has a name.

    ``security`` calls a certificate valid whose chain ``codesign`` cannot build.
    """
    small = scratch / "small.txt"
    small.write_text("small", encoding="ascii")
    command = ["codesign", "--force", "--sign", signer.identity, "--timestamp=none"]
    done = signer.run([*command, "--keychain", str(signer.keychain), str(small)])
    said = f"{done.stdout or ''}\n{done.stderr or ''}".strip()
    if done.returncode == 0:
        return
    if "unable to build chain" in said:
        read = ["openssl", "x509", "-in", str(scratch / "certificate.pem"), "-noout"]
        issuer = (signer.run([*read, "-issuer"]).stdout or "").strip()
        raise SigningError(
            "nothing was signed: macOS finds no way from the certificate to a root it knows. "
            f"The certificate above it is missing or not found ({issuer})\n{said}"
        )
    raise SigningError(
        f"nothing was signed: codesign cannot use the certificate\n{said}"
    )


def warn_before_expiry(run: Run, keychain: Path, scratch: Path) -> None:
    """Say so in the log when the certificate ends within ``RENEW_WITHIN``."""
    pem = scratch / "certificate.pem"
    pem.write_text(
        checked(
            run,
            [
                "security",
                "find-certificate",
                "-c",
                CERTIFICATE_KIND,
                "-p",
                str(keychain),
            ],
            "reading the certificate",
        ),
        encoding="ascii",
    )
    read = ["openssl", "x509", "-in", str(pem), "-noout"]
    end = checked(run, [*read, "-enddate"], "reading the certificate").strip()
    end = end.removeprefix("notAfter=")
    if run([*read, "-checkend", str(RENEW_WITHIN)]).returncode != 0:
        print(f"::warning::The Developer ID certificate ends on {end}: renew it.")
    else:
        print(f"[signing] the Developer ID certificate is valid until {end}")


def listed_keychains(run: Run) -> list[str]:
    """The keychains in which macOS looks for this user, in their order."""
    command = ["security", "list-keychains", "-d", "user"]
    return re.findall(r'"([^"]+)"', checked(run, command, "listing keychains"))


@contextmanager
def developer_id(run: Run, account: Account) -> Iterator[Signer]:
    """A signer with the owner's certificate, in a keychain that exists only meanwhile."""
    with tempfile.TemporaryDirectory(prefix=SIGNING) as folder:
        scratch = Path(folder)
        keychain = scratch / "signing.keychain-db"
        lock = secrets.token_hex(24)
        p12 = scratch / "certificate.p12"
        p12.write_bytes(account.certificate)
        before = listed_keychains(run)

        def security(*arguments: str) -> None:
            checked(run, ["security", *arguments], f"security {arguments[0]}")

        security("create-keychain", "-p", lock, str(keychain))
        try:
            security("set-keychain-settings", "-u", "-t", "21600", str(keychain))
            security("unlock-keychain", "-p", lock, str(keychain))
            import_intermediates(run, keychain)
            security(
                *("import", str(p12), "-f", "pkcs12", "-P", account.password),
                *("-T", "/usr/bin/codesign", "-k", str(keychain)),
            )
            p12.unlink()
            security(
                *("set-key-partition-list", "-S", "apple-tool:,apple:,codesign:"),
                *("-s", "-k", lock, str(keychain)),
            )
            security("list-keychains", "-d", "user", "-s", *before, str(keychain))
            identity = find_identity(run, keychain)
            warn_before_expiry(run, keychain, scratch)
            signer = Signer(run, identity, keychain, hardened=True)
            try_to_sign(signer, scratch)
            yield signer
        finally:
            run(["security", "list-keychains", "-d", "user", "-s", *before])
            run(["security", "delete-keychain", str(keychain)])


def clean(run: Run) -> None:
    """Remove what a build that was cut off left: certificate, keychain, key and upload."""
    listed = listed_keychains(run)
    others = [one for one in listed if not Path(one).parent.name.startswith(SIGNING)]
    if others != listed:
        command = ["security", "list-keychains", "-d", "user", "-s", *others]
        checked(run, command, "putting the list of keychains back")
    scratch = Path(tempfile.gettempdir())
    left = [
        path
        for kind in (SIGNING, NOTARY, UPLOAD)
        for path in sorted(scratch.glob(f"{kind}*"))
    ]
    for folder in left:
        for keychain in folder.glob("*.keychain-db"):
            run(["security", "delete-keychain", str(keychain)])
        shutil.rmtree(folder)
    print(f"[signing] removed {len(left)} folders of a build that was cut off")


# Notarizing


@contextmanager
def notary_login(notary: Mapping[str, str]) -> Iterator[list[str]]:
    """The arguments with which notarytool signs in; the key is on disk only meanwhile."""
    if API_KEY[0] not in notary:
        yield [
            *("--apple-id", notary["APPLE_ID"]),
            *("--password", notary["APPLE_APP_PASSWORD"]),
            *("--team-id", notary["APPLE_TEAM_ID"]),
        ]
        return
    with tempfile.TemporaryDirectory(prefix=NOTARY) as folder:
        key = Path(folder) / "key.p8"
        key.touch(mode=0o600)
        key.write_text(
            notary["APPLE_API_KEY_P8"] + "\n", encoding="ascii", newline="\n"
        )
        yield [
            *("--key", str(key)),
            *("--key-id", notary["APPLE_API_KEY_ID"]),
            *("--issuer", notary["APPLE_API_ISSUER_ID"]),
        ]


@dataclass
class Notary:
    """Apple's notary service: what it is asked with, and how long it may take in all."""

    run: Run
    account: Mapping[str, str]
    minutes: float

    def __post_init__(self) -> None:
        self.until = time.monotonic() + self.minutes * 60

    def ask(self, *command: str) -> tuple[dict, str]:
        """What notarytool answers, and what it says when that is no answer."""
        with notary_login(self.account) as login:
            asked = ["xcrun", "notarytool", *command, *login, "--output-format", "json"]
            done = self.run(asked)
        try:
            answer = json.loads(done.stdout or "")
        except ValueError:
            answer = {}
        return answer, (done.stderr or "").strip() or answer.get("message", "")

    def submit(self, file: Path) -> str:
        """Send ``file`` to Apple and return the number under which it is there."""
        answer, said = self.ask("submit", str(file), "--no-wait")
        if not answer.get("id"):
            raise SigningError(f"Apple did not take {file.name}\n{said}")
        return answer["id"]

    def wait(self, submission: str, name: str) -> None:
        """Until Apple has accepted it; an error carries the list of what Apple objects to."""
        print(f"[signing] waiting for Apple to check {name} ({submission})")
        while True:
            left = max(1, round(self.until - time.monotonic()))
            answer, said = self.ask("wait", submission, "--timeout", f"{left}s")
            status = answer.get("status", "")
            if status == "Accepted":
                print(f"[signing] Apple accepted {name} ({submission})")
                return
            if status in ("Invalid", "Rejected"):
                with notary_login(self.account) as login:
                    log = ["xcrun", "notarytool", "log", submission, *login]
                    said = self.run(log).stdout or said
                raise Refused(
                    f"Apple did not notarize {name}: {status} "
                    f"(submission {submission})\n{said}"
                )
            if time.monotonic() + PAUSE >= self.until:
                raise SigningError(
                    f"Apple has not answered for {name} within {self.minutes:g} minutes "
                    f"(submission {submission}). It goes on checking: re-run the failed "
                    f"jobs of this run later, and they go on from there.\n{said}"
                )
            time.sleep(PAUSE)


class Refused(SigningError):
    """Apple's answer is no, and stays so for this file."""


@dataclass(frozen=True)
class Waiting:
    """What is at Apple, kept in a folder, so that a later run goes on instead of anew.

    ``state.json`` says which file waits (``app`` or ``dmg``) and under which number.
    """

    run: Run
    folder: Path | None

    def state(self) -> dict[str, str]:
        file = self.folder and self.folder / "state.json"
        return json.loads(file.read_text("utf-8")) if file and file.is_file() else {}

    def _write(self, state: dict[str, str]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "state.json").write_text(json.dumps(state), "utf-8")

    def keep(self, file: str, submission: str, app: Path, dmg: Path) -> None:
        if self.folder is None:
            return
        self._write({"file": file, "submission": submission})
        pack(self.run, app, self.folder / "app.zip")
        if file == "dmg":
            shutil.copy2(dmg, self.folder / "image.dmg")

    def restore(self, app: Path, dmg: Path) -> None:
        shutil.rmtree(app, ignore_errors=True)
        app.parent.mkdir(parents=True, exist_ok=True)
        packed = self.folder / "app.zip"
        command = ["ditto", "-x", "-k", str(packed), str(app.parent)]
        checked(self.run, command, "unpacking the app that waited")
        check_seal(self.run, app)
        if self.state()["file"] == "dmg":
            dmg.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.folder / "image.dmg", dmg)

    def forget(self) -> None:
        """Nothing waits; an empty state also takes the place of an older one that was kept."""
        if self.folder is not None:
            shutil.rmtree(self.folder, ignore_errors=True)
            self._write({})


def pack(run: Run, app: Path, file: Path) -> None:
    command = ["ditto", "-c", "-k", "--keepParent", str(app), str(file)]
    checked(run, command, "packing the app for Apple")


def staple(run: Run, target: Path) -> None:
    """Attach Apple's ticket, so that a Mac without a network finds it."""
    retried(run, ["xcrun", "stapler", "staple", str(target)], "attaching the ticket")
    checked(run, ["xcrun", "stapler", "validate", str(target)], "checking the ticket")


# The commands


def build_dmg(run: Run, app: Path, dmg: Path) -> None:
    dmg.parent.mkdir(parents=True, exist_ok=True)
    checked(
        run,
        [
            *("hdiutil", "create", "-volname", app.stem, "-srcfolder", str(app)),
            *("-ov", "-format", "UDZO", str(dmg)),
        ],
        "building the disk image",
    )


def package(
    run: Run,
    account: Account | None,
    app: Path,
    dmg: Path,
    folder: Path | None = None,
    minutes: float = NOTARY_MINUTES,
) -> None:
    """Sign ``app`` and write the disk image that carries it.

    ``folder`` holds what waited for Apple when an earlier run ended, and gets what waits
    when this one does. The app and the image have ``minutes`` together.
    """
    if account is None:
        sign_app(Signer(run), app)
        build_dmg(run, app, dmg)
        return
    waiting = Waiting(run, folder)
    notary = Notary(run, account.notary, minutes)
    with developer_id(run, account) as signer:
        at_apple = waiting.state()
        try:
            if at_apple:
                print(f"[signing] going on with the {at_apple['file']} that waited")
                waiting.restore(app, dmg)
            else:
                sign_app(signer, app)
            if at_apple.get("file") != "dmg":
                number = at_apple.get("submission")
                if not number:
                    with tempfile.TemporaryDirectory(prefix=UPLOAD) as scratch:
                        upload = Path(scratch) / f"{app.stem}.zip"
                        pack(run, app, upload)
                        number = notary.submit(upload)
                    waiting.keep("app", number, app, dmg)
                notary.wait(number, app.name)
                staple(run, app)
                build_dmg(run, app, dmg)
                signer.sign([dmg], identifier=f"{APP_ID}.dmg")
                at_apple = {"submission": notary.submit(dmg)}
                waiting.keep("dmg", at_apple["submission"], app, dmg)
            notary.wait(at_apple["submission"], dmg.name)
            staple(run, dmg)
        except Refused:
            waiting.forget()
            raise
        waiting.forget()


def tree(run: Run, account: Account | None, root: Path) -> None:
    """Sign the compiled libraries of a release tree; without an account they stay as built."""
    if account is None:
        print("[signing] the release tree keeps the signatures its packages came with")
        return
    with developer_id(run, account) as signer:
        print(
            f"[signing] signed {sign_libraries(signer, root)} files of the release tree"
        )


def verify(run: Run, app: Path, notarized: bool) -> None:
    """Check an installed app that has run: its seal, and Gatekeeper when ``notarized``."""
    check_seal(run, app)
    if notarized:
        checked(run, ["xcrun", "stapler", "validate", str(app)], "checking the ticket")
        said = run(["spctl", "--assess", "--type", "execute", "--verbose=4", str(app)])
        print(f"[signing] Gatekeeper: {(said.stderr or said.stdout or '').strip()}")
        if said.returncode != 0:
            raise SigningError("Gatekeeper does not accept the app")
    print("[signing] the app is intact after running")


def check(account: Account | None, output: str) -> None:
    """Say in one line which way this build goes, and tell the workflow."""
    if account is None:
        print(
            "::notice::macOS app: no Apple Developer secrets, so it is signed ad hoc "
            "and not notarized."
        )
    else:
        way = "API key" if API_KEY[0] in account.notary else "Apple Account"
        print(
            f"::notice::macOS app: signed with Developer ID, notarized with the {way}."
        )
    if output:
        with open(output, "a", encoding="utf-8") as file:
            file.write(f"signed={'false' if account is None else 'true'}\n")


def main(argv: list[str] | None = None, run: Run = run_tool) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="say whether this build is signed")
    each = commands.add_parser("tree", help="sign the libraries of a release tree")
    each.add_argument("path", type=Path)
    pack = commands.add_parser("package", help="sign the app and build its disk image")
    pack.add_argument("--app", type=Path, required=True)
    pack.add_argument("--dmg", type=Path, required=True)
    pack.add_argument("--waiting", type=Path, help="what waits for Apple between runs")
    pack.add_argument("--minutes", type=float, default=NOTARY_MINUTES)
    each = commands.add_parser("verify", help="check an installed app after it has run")
    each.add_argument("path", type=Path)
    each.add_argument("--notarized", action="store_true")
    each = commands.add_parser(
        "harden",
        help="sign ad hoc with the hardened runtime, to try it without an account",
    )
    each.add_argument("path", type=Path)
    commands.add_parser("clean", help="remove what a build that was cut off left")
    args = parser.parse_args(argv)

    match args.command:
        case "check":
            check(read_account(os.environ), os.environ.get("GITHUB_OUTPUT", ""))
        case "tree":
            tree(run, read_account(os.environ), args.path)
        case "package":
            account = read_account(os.environ)
            package(run, account, args.app, args.dmg, args.waiting, args.minutes)
        case "verify":
            verify(run, args.path, args.notarized)
        case "harden":
            sign_app(Signer(run, hardened=True), args.path)
        case "clean":
            clean(run)
    return 0


if __name__ == "__main__":
    # The log of the workflow gives each line its time only when it comes at once.
    sys.stdout.reconfigure(line_buffering=True)
    try:
        sys.exit(main())
    except SigningError as error:
        print(f"::error::{error}".replace("\n", "%0A"), file=sys.stderr)
        sys.exit(1)
