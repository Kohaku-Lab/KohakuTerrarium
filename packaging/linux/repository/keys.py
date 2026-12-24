"""The keys that sign the apt and dnf index.

There are always two: the one the release workflow signs with, and a spare. Users get both
public keys with the source, so when the first one is lost or stolen the spare takes over
and nobody has to do anything. No command here prints a private key.

For the owner of the repository, with gpg and a signed-in gh::

    python packaging/linux/repository/keys.py make --spare kt-spare-key.asc
        makes both keys, puts the first into the secret PACKAGE_SIGNING_KEY and the public
        ones into the variable PACKAGE_SIGNING_KEYRING, and writes the spare to a file:
        keep that file offline, for example in a password manager
    python packaging/linux/repository/keys.py replace --with kt-spare-key.asc --spare NEW.asc
        the spare becomes the signing key, and there is a new spare

For the workflow and for trials::

    keys.py load --home DIR       PACKAGE_SIGNING_KEY into a gpg home; prints its fingerprint
    keys.py check --keyring FILE  whether PACKAGE_SIGNING_KEY signs what users trust
    keys.py throwaway --home DIR --keyring FILE       a key for a trial, likewise
    keys.py sign --home DIR --key FINGERPRINT RPM...  signs packages, before the release
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SECRET = "PACKAGE_SIGNING_KEY"
KEYRING = "PACKAGE_SIGNING_KEYRING"
REPOSITORY = "Kohaku-Lab/KohakuTerrarium"
OWNER = "KohakuTerrarium packages"


def gpg(home: Path, *command: str, given: bytes | None = None) -> bytes:
    # a relative home works for the gpg of Git for Windows too
    done = subprocess.run(
        ["gpg", "--homedir", ".", "--batch", "--quiet", "--no-tty", *command],
        input=given,
        stdout=subprocess.PIPE,
        check=True,
        cwd=home,
    )
    return done.stdout


def fingerprints(home: Path) -> list[str]:
    """The keys of ``home``, in the order they came."""
    listing = gpg(home, "--list-keys", "--with-colons").decode()
    records = [line.split(":") for line in listing.splitlines()]
    return [
        after[9]
        for record, after in zip(records, records[1:])
        if record[0] == "pub" and after[0] == "fpr"
    ]


def new_key(home: Path, name: str) -> str:
    known = fingerprints(home)
    gpg(
        home,
        *("--pinentry-mode", "loopback", "--passphrase", ""),
        *("--quick-generate-key", name, "rsa4096", "sign", "never"),
    )
    return next(key for key in fingerprints(home) if key not in known)


def public_keys(home: Path, *keys: str) -> bytes:
    return gpg(home, "--armor", "--export", *keys)


def private_key(home: Path, key: str) -> bytes:
    return gpg(home, "--armor", "--export-secret-keys", key)


def close(home: Path) -> None:
    """End the agent gpg started for ``home``, which holds its folder."""
    subprocess.run(["gpgconf", "--homedir", ".", "--kill", "all"], cwd=home)


def hand_over(home: Path, signing: str, spare: str, spare_file: Path) -> None:
    """The signing key and the public keys to GitHub, the spare to its file."""
    descriptor = os.open(spare_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with open(descriptor, "wb") as file:
        file.write(private_key(home, spare))
    for command, value in (
        (["gh", "variable", "set", KEYRING], public_keys(home, signing, spare)),
        (["gh", "secret", "set", SECRET], private_key(home, signing)),
    ):
        subprocess.run([*command, "--repo", REPOSITORY], input=value, check=True)
    print(f"signs:  {signing}  (secret {SECRET})")
    print(f"spare:  {spare}  ({spare_file}: keep it offline, and only there)")


def make(args: argparse.Namespace, home: Path) -> None:
    signing = new_key(home, f"{OWNER} 1")
    hand_over(home, signing, new_key(home, f"{OWNER} 2"), args.spare)


def replace(args: argparse.Namespace, home: Path) -> None:
    gpg(home, "--import", given=getattr(args, "with").read_bytes())
    (signing,) = fingerprints(home)
    spare = new_key(home, f"{OWNER}, spare after {signing[-8:]}")
    hand_over(home, signing, spare, args.spare)


def load(args: argparse.Namespace) -> None:
    private_home(args.home)
    gpg(args.home, "--import", given=os.environ[SECRET].encode())
    (key,) = fingerprints(args.home)
    print(key)


def check(args: argparse.Namespace) -> None:
    """Sign with the secret, and verify with nothing but the public keys users get."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        ours, theirs = Path(folder) / "ours", Path(folder) / "theirs"
        private_home(ours)
        private_home(theirs)
        gpg(ours, "--import", given=os.environ[SECRET].encode())
        gpg(theirs, "--import", given=args.keyring.read_bytes())
        signed = gpg(ours, "--clearsign", given=b"KohakuTerrarium\n")
        gpg(theirs, "--decrypt", given=signed)
        if len(fingerprints(theirs)) < 2:
            print("warning: the keyring has no spare key", file=sys.stderr)
    print(f"{SECRET} signs what users trust")


def throwaway(args: argparse.Namespace) -> None:
    private_home(args.home)
    key = new_key(args.home, "KohakuTerrarium trial, never trust this key")
    spare = new_key(args.home, "KohakuTerrarium trial spare, never trust this key")
    args.keyring.write_bytes(public_keys(args.home, key, spare))
    print(key)


def sign(args: argparse.Namespace) -> None:
    """dnf checks the signature inside each .rpm; apt has the checksum in its index."""
    subprocess.run(
        [
            *("rpmsign", "--addsign", "--define", f"_gpg_name {args.key}"),
            *("--define", "__gpg /usr/bin/gpg", *args.packages),
        ],
        env={**os.environ, "GNUPGHOME": str(args.home)},
        stdout=subprocess.DEVNULL,
        check=True,
    )


def private_home(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    home.chmod(0o700)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("make", "replace"):
        command = commands.add_parser(name)
        command.add_argument("--spare", type=Path, required=True)
        if name == "replace":
            command.add_argument("--with", type=Path, required=True)
    in_workflow = {
        "load": load,
        "check": check,
        "throwaway": throwaway,
        "sign": sign,
    }
    for name in in_workflow:
        command = commands.add_parser(name)
        if name != "check":
            command.add_argument("--home", type=Path, required=True)
        if name in ("check", "throwaway"):
            command.add_argument("--keyring", type=Path, required=True)
        if name == "sign":
            command.add_argument("--key", required=True)
            command.add_argument("packages", nargs="+")
    args = parser.parse_args(argv)

    if args.command in in_workflow:
        in_workflow[args.command](args)
        return 0
    if args.spare.exists():
        parser.error(f"{args.spare} exists already")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = Path(folder)
        private_home(home)
        try:
            {"make": make, "replace": replace}[args.command](args, home)
        finally:
            close(home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
