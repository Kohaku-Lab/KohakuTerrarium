"""``packaging/desktop/macos/signing.py`` against a model of the Mac tools.

``Mac`` keeps what the real tools would leave behind: who signed which file and how,
the seal of the app, the keychains, and the verdict of a notary that refuses what
Apple's refuses.
"""

import base64
import json
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from tests.helpers.scripts import load_script

signing = load_script("packaging/desktop/macos/signing.py")

DEVELOPER_ID = "Developer ID Application: Somebody (ABCDE12345)"
LIBRARY_VALIDATION = "com.apple.security.cs.disable-library-validation"
SECRETS = {
    "APPLE_CERTIFICATE_P12": base64.b64encode(b"certificate").decode(),
    "APPLE_CERTIFICATE_PASSWORD": "p12-secret",
}
API = {
    "APPLE_API_KEY_P8": "-----BEGIN PRIVATE KEY-----\nkey-secret\n-----END PRIVATE KEY-----",
    "APPLE_API_KEY_ID": "KEYID12345",
    "APPLE_API_ISSUER_ID": "issuer",
}
ACCOUNT = {
    "APPLE_ID": "somebody@example.com",
    "APPLE_APP_PASSWORD": "app-secret",
    "APPLE_TEAM_ID": "ABCDE12345",
}


def thin(kind: int) -> bytes:
    return b"\xcf\xfa\xed\xfe" + struct.pack("<3I", 0x0100000C, 0, kind) + bytes(16)


def fat(kind: int, *, wide: bool = False) -> bytes:
    if wide:
        head = struct.pack(">2I2I2Q2I", 0xCAFEBABF, 1, 7, 3, 64, 32, 14, 0)
    else:
        head = struct.pack(">2I5I", 0xCAFEBABE, 1, 7, 3, 64, 32, 14)
    return head.ljust(64, b"\0") + thin(kind)


EXECUTE, DYLIB, BUNDLE = 2, 6, 8


class Mac:
    def __init__(self, certificate: str = DEVELOPER_ID, valid: bool = True):
        self.certificate, self.valid = certificate, valid
        self.signatures: dict[Path, dict] = {}
        self.seals: dict[Path, dict] = {}
        self.keychains = {"/login.keychain-db"}
        self.search_list = ["/login.keychain-db"]
        self.accepted: set[str] = set()
        self.tickets: set[Path] = set()
        self.zipped: dict[Path, Path] = {}
        self.packed: dict[Path, dict] = {}
        self.submissions = 0
        self.answers: dict[str, dict] = {}
        # How often Apple is asked for an answer before it has one.
        self.slow = 0
        self.keys_seen: list[Path] = []
        self.fail: str = ""
        self.inside: set[str] = set()

    def __call__(self, command):
        name = Path(command[0]).name
        words = command[1:]
        if name == "xcrun":
            name, words = words[0], words[1:]
        if self.fail and self.fail in command:
            return subprocess.CompletedProcess(command, 1, "", "it did not work")
        code, out = getattr(self, name)(words)
        return subprocess.CompletedProcess(command, code, out, "")

    @staticmethod
    def after(words, option, default=None):
        return words[words.index(option) + 1] if option in words else default

    def code_in(self, root: Path) -> list[Path]:
        magic = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf")
        return [
            path
            for path in root.rglob("*")
            if path.is_file() and path.read_bytes()[:4] in magic
        ]

    def state(self, app: Path) -> dict:
        return {
            path: (path.read_bytes(), json.dumps(self.signatures.get(path)))
            for path in app.rglob("*")
            if path.is_file()
        }

    # the tools

    def codesign(self, words):
        if words[-1].endswith("small.txt"):
            # The certificate of a new Mac: nothing between it and Apple's root.
            if "DeveloperIDG2CA.cer" not in self.inside:
                return 1, "Warning: unable to build chain to self-signed root"
            return 0, ""
        if "--verify" in words:
            app = Path(words[-1])
            unsigned = [p for p in self.code_in(app) if p not in self.signatures]
            return int(bool(unsigned) or self.seals.get(app) != self.state(app)), ""
        takes_value = {"--sign", "--keychain", "--options", "--entitlements"}
        takes_value.add("--identifier")
        paths, skip = [], False
        for word in words:
            if skip or word.startswith("--"):
                skip = not skip and word in takes_value
                continue
            paths.append(Path(word))
        entitlements = self.after(words, "--entitlements")
        signature = {
            "by": self.after(words, "--sign"),
            "runtime": self.after(words, "--options") == "runtime",
            "timestamp": "--timestamp" in words,
            "entitlements": (
                plistlib.loads(Path(entitlements).read_bytes()) if entitlements else {}
            ),
        }
        for path in paths:
            if path.is_dir():
                info = plistlib.loads((path / "Contents/Info.plist").read_bytes())
                main = path / "Contents/MacOS" / info["CFBundleExecutable"]
                self.signatures[main] = signature
                self.seals[path] = self.state(path)
            else:
                self.signatures[path] = signature
        return 0, ""

    def security(self, words):
        match words[0]:
            case "create-keychain":
                self.keychains.add(words[-1])
            case "import":
                self.inside.add(Path(words[1]).name)
            case "delete-keychain":
                self.keychains.discard(words[-1])
            case "list-keychains" if "-s" in words:
                self.search_list = words[words.index("-s") + 1 :]
            case "list-keychains":
                return 0, "".join(f'    "{name}"\n' for name in self.search_list)
            case "find-certificate":
                return 0, "PEM\n"
            case "find-identity":
                if not self.certificate or ("-v" in words and not self.valid):
                    return 0, "     0 valid identities found\n"
                return 0, f'  1) {"A" * 40} "{self.certificate}"\n'
        return 0, ""

    def openssl(self, words):
        if "-issuer" in words:
            return 0, "issuer=CN=Developer ID Certification Authority, OU=G2\n"
        return 0, "notAfter=Dec 23 00:00:00 2027 GMT\n"

    def ditto(self, words):
        source, target = Path(words[-2]), Path(words[-1])
        if "-x" in words:
            with tarfile.open(source) as packed:
                packed.extractall(target, filter="data")
                app = target / packed.getnames()[0]
            # A signature lies in the files, and the seal in the bundle.
            old = self.packed[source]
            self.signatures |= {app / k: v for k, v in old["signatures"].items()}
            self.seals[app] = self.state(app)
            self.tickets |= {app} if old["ticket"] else set()
            return 0, ""
        with tarfile.open(target, "w") as packed:
            packed.add(source, source.name)
        self.packed[target] = {
            "signatures": {
                path.relative_to(source): one
                for path, one in self.signatures.items()
                if path.is_relative_to(source)
            },
            "ticket": source in self.tickets,
        }
        self.zipped[target] = source
        return 0, ""

    def hdiutil(self, words):
        dmg = Path(words[-1])
        dmg.write_bytes(b"image")
        self.zipped[dmg] = Path(self.after(words, "-srcfolder"))
        return 0, ""

    def notarytool(self, words):
        if words[0] == "log":
            return 0, json.dumps({"issues": self.objections})
        if "--key" in words:
            key = Path(self.after(words, "--key"))
            assert key.read_text(encoding="ascii").startswith("-----BEGIN PRIVATE KEY")
            self.keys_seen.append(key)
        if words[0] == "wait":
            if self.slow:
                self.slow -= 1
                return 1, ""
            answer = self.answers[words[1]]
            return int(answer["status"] != "Accepted"), json.dumps(answer)
        assert "--no-wait" in words
        self.submissions += 1
        number = f"sub-{self.submissions}"
        upload = Path(words[1])
        app = self.zipped[upload]
        checked = self.code_in(app) + ([upload] if upload.suffix == ".dmg" else [])
        self.objections = []
        for path in checked:
            signature = self.signatures.get(path)
            if not signature or signature["by"] == "-" or not signature["timestamp"]:
                self.objections.append(f"{path.name}: not signed with a Developer ID")
            elif path.read_bytes() == thin(EXECUTE) and not signature["runtime"]:
                self.objections.append(f"{path.name}: no hardened runtime")
            elif "com.apple.security.get-task-allow" in signature["entitlements"]:
                self.objections.append(f"{path.name}: get-task-allow")
        if self.objections:
            self.answers[number] = {"id": number, "status": "Invalid"}
        else:
            self.accepted |= {upload.name, app.name}
            self.answers[number] = {"id": number, "status": "Accepted"}
        return 0, json.dumps({"id": number, "message": "Successfully uploaded file"})

    def stapler(self, words):
        target = Path(words[-1])
        if words[0] == "staple" and target.name in self.accepted:
            self.tickets.add(target)
        return int(target not in self.tickets), ""


@pytest.fixture
def app(tmp_path):
    """The shape of the real bundle: the interpreter three times, libraries of all kinds."""
    app = tmp_path / "KohakuTerrarium.app"
    files = {
        "Contents/MacOS/kohakuterrarium-desktop": thin(EXECUTE),
        "Contents/Resources/python/bin/python": thin(EXECUTE),
        "Contents/Resources/python/bin/python3": thin(EXECUTE),
        "Contents/Resources/python/bin/python3.13": thin(EXECUTE),
        "Contents/Resources/python/bin/pip3": b"#!/bin/sh\n",
        "Contents/Resources/python/lib/libpython3.13.dylib": thin(DYLIB),
        "Contents/Resources/python/lib/tool-without-suffix": thin(EXECUTE),
        "Contents/Resources/bootstrap/zstandard/backend_c.so": fat(BUNDLE),
        "Contents/Resources/bootstrap/zstandard/__init__.py": b"VALUE = 1\n",
    }
    for name, data in files.items():
        (app / name).parent.mkdir(parents=True, exist_ok=True)
        (app / name).write_bytes(data)
    (app / "Contents/Info.plist").write_bytes(
        plistlib.dumps({"CFBundleExecutable": "kohakuterrarium-desktop"})
    )
    return app


def package(monkeypatch, mac, app, env, *options):
    for name in (*SECRETS, *API, *ACCOUNT):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    dmg = app.parent / "out" / "KohakuTerrarium_3.0.0_aarch64.dmg"
    command = ["package", "--app", str(app), "--dmg", str(dmg)]
    signing.main([*command, *map(str, options)], run=mac)
    return dmg


@pytest.mark.parametrize(
    "way", [API, ACCOUNT, API | ACCOUNT], ids=["key", "id", "both"]
)
def test_with_an_account_apple_accepts_the_app_and_its_image(monkeypatch, app, way):
    mac = Mac()
    dmg = package(monkeypatch, mac, app, SECRETS | way)

    assert mac.tickets == {app, dmg}
    entitled = {
        path.name
        for path, signature in mac.signatures.items()
        if LIBRARY_VALIDATION in signature["entitlements"]
    }
    # only the interpreter loads libraries of other people
    assert entitled == {"python", "python3", "python3.13"}
    libraries = [p for p in mac.signatures if p.suffix in (".so", ".dylib")]
    assert len(libraries) == 2
    assert not any(mac.signatures[path]["entitlements"] for path in libraries)
    # nothing of the account stays on the machine
    assert mac.keychains == {"/login.keychain-db"}
    assert mac.search_list == ["/login.keychain-db"]
    assert not any(key.exists() for key in mac.keys_seen)


def test_without_an_account_the_app_is_whole_and_nothing_goes_to_apple(
    monkeypatch, app
):
    mac = Mac()
    dmg = package(monkeypatch, mac, app, {name: "" for name in SECRETS | API})

    assert dmg.is_file()
    assert {signature["by"] for signature in mac.signatures.values()} == {"-"}
    assert (mac.submissions, mac.tickets) == (0, set())
    signing.main(["verify", str(app)], run=mac)
    (app / "Contents/Resources/bootstrap/new.pyc").write_bytes(b"cache")
    with pytest.raises(signing.SigningError, match="checking the signature"):
        signing.main(["verify", str(app)], run=mac)


@pytest.mark.parametrize(
    ("env", "missing"),
    [
        (SECRETS, ["APPLE_API_KEY_P8", "APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID"]),
        (API, ["APPLE_CERTIFICATE_P12", "APPLE_CERTIFICATE_PASSWORD"]),
        (SECRETS | {"APPLE_ID": "a", "APPLE_TEAM_ID": "t"}, ["APPLE_APP_PASSWORD"]),
        (SECRETS | API | {"APPLE_API_KEY_ID": " "}, ["APPLE_API_KEY_ID"]),
    ],
    ids=["no notary", "no certificate", "half an account", "blank value"],
)
def test_a_part_of_the_secrets_is_an_error_that_names_the_rest(
    monkeypatch, app, env, missing
):
    mac = Mac()
    with pytest.raises(signing.SigningError) as error:
        package(monkeypatch, mac, app, env)
    assert str(error.value).split(": ")[1].split(", ") == missing
    assert mac.signatures == {}


@pytest.mark.parametrize(
    ("mac", "names"),
    [
        (Mac("Apple Development: Somebody (X)"), "Apple Development"),
        (Mac(valid=False), "expired"),
        (Mac(""), "none"),
    ],
    ids=["wrong kind", "expired", "no private key"],
)
def test_an_unusable_certificate_is_explained_and_removed(monkeypatch, app, mac, names):
    with pytest.raises(signing.SigningError, match=names):
        package(monkeypatch, mac, app, SECRETS | API)
    assert mac.keychains == {"/login.keychain-db"}


@pytest.mark.parametrize("late", ["app", "dmg"])
def test_a_late_answer_of_apple_costs_no_new_submission(monkeypatch, app, late):
    """The runner of the first attempt is gone; the next one has only the kept folder."""
    folder = app.parent / "at-apple"
    first = Mac()
    ask = first.notarytool

    def notarytool(words):
        first.slow = int(words[0] == "wait" and words[1] == number)
        return ask(words)

    number = "sub-1" if late == "app" else "sub-2"
    first.notarytool = notarytool
    options = ("--waiting", folder, "--minutes", 0)
    with pytest.raises(signing.SigningError, match=f"not answered.*{number}.*re-run"):
        package(monkeypatch, first, app, SECRETS | API, *options)
    assert json.loads((folder / "state.json").read_text()) == {
        "file": late,
        "submission": number,
    }

    shutil.rmtree(app)
    shutil.rmtree(app.parent / "out", ignore_errors=True)
    then = Mac()
    # What Apple knows, and what lies in the files that were kept.
    for name in ("answers", "accepted", "submissions", "packed", "zipped"):
        setattr(then, name, getattr(first, name))
    dmg = package(monkeypatch, then, app, SECRETS | API, *options)
    assert then.submissions == 2, "the app once and the image once, over both attempts"
    assert {app, dmg} <= then.tickets
    assert then.codesign(["--verify", str(app)])[0] == 0
    # A third attempt, after a fault further on, does not take the old files.
    assert json.loads((folder / "state.json").read_text()) == {}
    assert [path.name for path in folder.iterdir()] == ["state.json"]


def test_a_lost_connection_is_no_answer(monkeypatch, app):
    pauses = []
    monkeypatch.setattr(signing.time, "sleep", pauses.append)
    mac = Mac()
    mac.slow = 3
    package(monkeypatch, mac, app, SECRETS | API, "--minutes", 10)
    assert len(pauses) == 3 and mac.submissions == 2


def test_what_apple_refused_is_not_taken_up_again(monkeypatch, app):
    folder = app.parent / "at-apple"
    entitlements = app.parent / "debug.entitlements"
    entitlements.write_bytes(plistlib.dumps({"com.apple.security.get-task-allow": 1}))
    monkeypatch.setattr(signing, "APP_ENTITLEMENTS", entitlements)
    with pytest.raises(signing.Refused, match="Invalid.*sub-1"):
        package(monkeypatch, Mac(), app, SECRETS | API, "--waiting", folder)
    assert json.loads((folder / "state.json").read_text()) == {}


def test_a_certificate_without_the_one_above_it_has_a_name(monkeypatch, app):
    """A new Mac does not have Apple's, and codesign alone says errSecInternalComponent."""
    files = dict(signing.INTERMEDIATES)
    monkeypatch.setattr(signing, "INTERMEDIATES", {})
    mac = Mac()
    with pytest.raises(signing.SigningError, match="nothing was signed.*OU=G2") as said:
        package(monkeypatch, mac, app, SECRETS | API)
    assert "unable to build chain" in str(said.value)
    assert not mac.signatures and mac.keychains == {"/login.keychain-db"}

    other = {path: "0" * 64 for path in files}
    monkeypatch.setattr(signing, "INTERMEDIATES", other)
    with pytest.raises(signing.SigningError, match="is not the certificate that Apple"):
        package(monkeypatch, Mac(), app, SECRETS | API)


@pytest.mark.skipif(sys.platform == "win32", reason="accounts of POSIX")
@pytest.mark.parametrize("tool", ["security", "codesign"])
def test_macos_is_asked_in_the_home_of_the_account(monkeypatch, tmp_path, tool):
    """Its service reads the keychains of the account, whatever HOME a runner sets."""
    (tmp_path / tool).write_text("#!/bin/sh\necho $HOME\n")
    (tmp_path / tool).chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    monkeypatch.setenv("HOME", str(tmp_path / "of the runner"))
    said = signing.run_tool([tool]).stdout.strip()
    assert said == signing.pwd.getpwuid(os.getuid()).pw_dir


def test_what_a_build_that_was_cut_off_left_is_removed(monkeypatch, tmp_path):
    monkeypatch.setattr(signing.tempfile, "tempdir", str(tmp_path))
    mac = Mac()
    keychain = tmp_path / "kt-signing-a1" / "signing.keychain-db"
    for path in (keychain, tmp_path / "kt-notary-b2/key.p8", tmp_path / "other/file"):
        path.parent.mkdir()
        path.write_text("secret")
    mac.keychains.add(str(keychain))
    mac.search_list = ["/login.keychain-db", str(keychain), "/another.keychain-db"]
    signing.main(["clean"], run=mac)
    assert [path.name for path in tmp_path.iterdir()] == ["other"]
    assert mac.search_list == ["/login.keychain-db", "/another.keychain-db"]
    assert mac.keychains == {"/login.keychain-db"}


def test_a_refusal_carries_what_apple_objects_to(monkeypatch, app):
    mac = Mac()
    monkeypatch.setattr(signing, "sign_app", lambda signer, app: None)
    with pytest.raises(signing.SigningError, match="Invalid(.|\n)*libpython3.13.dylib"):
        package(monkeypatch, mac, app, SECRETS | API)
    assert mac.tickets == set()
    assert mac.keychains == {"/login.keychain-db"}


@pytest.mark.parametrize("step", ["import", "set-key-partition-list", "submit"])
def test_an_error_never_shows_a_secret(monkeypatch, app, step):
    mac = Mac()
    mac.fail = step
    with pytest.raises(signing.SigningError) as error:
        package(monkeypatch, mac, app, SECRETS | ACCOUNT)
    assert "it did not work" in str(error.value)
    assert "secret" not in str(error.value)


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (thin(EXECUTE), EXECUTE),
        (thin(BUNDLE), BUNDLE),
        (fat(DYLIB), DYLIB),
        (fat(EXECUTE, wide=True), EXECUTE),
        (b"\xca\xfe\xba\xbe\x00\x00\x00\x41" + bytes(64), None),
        (b"\xca\xfe\xba\xbe", None),
        (b"\xcf\xfa\xed\xfe", None),
        (b"#!/bin/sh\n", None),
        (b"", None),
    ],
    ids=[
        *("program", "bundle", "universal", "universal 64"),
        *("java class", "cut universal", "cut thin", "script", "empty"),
    ],
)
def test_mach_o_files_are_known_by_their_content(tmp_path, data, kind):
    path = tmp_path / "file"
    path.write_bytes(data)
    assert signing.mach_o_type(path) == kind
