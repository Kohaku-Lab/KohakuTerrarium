"""Give the release workflow what it needs to sign and notarize the macOS app.

For the owner of the Apple Developer account, on any computer with a signed-in gh::

    python packaging/desktop/macos/account.py

It makes the request for a Developer ID certificate, opens the two pages of Apple, takes
what you download there and puts the five ``APPLE_*`` secrets into the repository. Run it
again to go on where it stopped, and once a year for a new certificate (``--renew``).
No private value is ever printed.
"""

import argparse
import base64
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.request
import webbrowser
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

REPOSITORY = "Kohaku-Lab/KohakuTerrarium"
KIND = "Developer ID Application"
CERTIFICATES = "https://developer.apple.com/account/resources/certificates/add"
KEYS = "https://appstoreconnect.apple.com/access/integrations/api"
INTERMEDIATE = "https://www.apple.com/certificateauthority/DeveloperIDG2CA.cer"
RECENT = 3600
ISSUER = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


class NotUsable(Exception):
    """What was downloaded is not what is needed; the text says what to do."""


def write_private(path: Path, content: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with open(descriptor, "wb") as file:
        file.write(content)


def private_key(folder: Path) -> rsa.RSAPrivateKey:
    """The key of the certificate, made at the first run."""
    path = folder / "developer-id.key"
    if path.exists():
        return serialization.load_pem_private_key(path.read_bytes(), None)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    write_private(
        path,
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    return key


def signing_request(folder: Path, key: rsa.RSAPrivateKey) -> Path:
    """The file Apple's page asks for."""
    path = folder / "developer-id.certSigningRequest"
    name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "KohakuTerrarium Developer ID")]
    )
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(name)
        .sign(key, hashes.SHA256())
    )
    path.write_bytes(request.public_bytes(serialization.Encoding.PEM))
    return path


def read_certificate(path: Path, key: rsa.RSAPrivateKey) -> x509.Certificate:
    """The downloaded certificate, once it is sure that the app can be signed with it."""
    content = path.read_bytes()
    try:
        certificate = x509.load_der_x509_certificate(content)
    except ValueError:
        raise NotUsable(f"{path.name} is not a certificate") from None
    names = certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    name = str(names[0].value) if names else ""
    if not name.startswith(KIND):
        raise NotUsable(
            f'{path.name} is "{name}": choose "{KIND}" on the page of Apple'
        )
    if certificate.public_key().public_numbers() != key.public_key().public_numbers():
        raise NotUsable(
            f"{path.name} was made from another request: upload the file named above"
        )
    if certificate.not_valid_after_utc < datetime.now(timezone.utc) + timedelta(30):
        raise NotUsable(f"{path.name} ends on {certificate.not_valid_after_utc:%F}")
    return certificate


def chain(certificate: x509.Certificate, intermediate: bytes) -> x509.Certificate:
    """Apple's certificate above ours: a Mac that lacks it trusts ours only with it."""
    above = x509.load_der_x509_certificate(intermediate)
    try:
        certificate.verify_directly_issued_by(above)
    except Exception:
        raise NotUsable(
            'the certificate comes from the older authority: choose "G2 Sub-CA" on the page of Apple'
        ) from None
    return above


def packed(
    key: rsa.RSAPrivateKey,
    certificate: x509.Certificate,
    above: x509.Certificate,
    password: str,
) -> bytes:
    """The ``.p12`` file, in the older encryption that ``security import`` can read."""
    encryption = (
        serialization.PrivateFormat.PKCS12.encryption_builder()
        .key_cert_algorithm(pkcs12.PBES.PBESv1SHA1And3KeyTripleDESCBC)
        .hmac_hash(hashes.SHA1())
        .build(password.encode())
    )
    return pkcs12.serialize_key_and_certificates(
        b"KohakuTerrarium Developer ID", key, certificate, [above], encryption
    )


def newest(folder: Path, pattern: str, since: float) -> Path | None:
    found = [p for p in folder.glob(pattern) if p.stat().st_mtime >= since]
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def ask_for(
    pattern: str,
    downloads: Path,
    since: float,
    usable: Callable[[Path], object],
):
    """Wait until a file like ``pattern`` was downloaded and ``usable`` takes it."""
    while True:
        said = input("   Press Enter when it is downloaded, or give its path: ")
        said = said.strip().strip("'\"")
        path = Path(said).expanduser() if said else newest(downloads, pattern, since)
        if path is None or not path.is_file():
            print(f"   There is no {pattern} of the last hour in {downloads}.")
            continue
        try:
            return usable(path)
        except NotUsable as error:
            print(f"   {error}.")


def read_key(path: Path) -> tuple[str, str]:
    """``(Key ID, text)`` of a downloaded App Store Connect key."""
    text = path.read_text(encoding="ascii", errors="replace").strip()
    if "BEGIN PRIVATE KEY" not in text:
        raise NotUsable(f"{path.name} is not a key of App Store Connect")
    named = re.fullmatch(r"AuthKey_([A-Z0-9]{8,12})(?: ?\(\d+\))?\.p8", path.name)
    if named is None:
        raise NotUsable(f"{path.name} lost its name: Apple calls it AuthKey_<ID>.p8")
    return named[1], text


def ask_issuer() -> str:
    while True:
        said = input("   Issuer ID (above the list of keys, copy it): ").strip().lower()
        if ISSUER.fullmatch(said):
            return said
        print("   It looks like 57246542-96fe-1a63-e053-0824d011072a.")


def hand_over(values: dict[str, str]) -> None:
    for name, value in values.items():
        subprocess.run(
            ["gh", "secret", "set", name, "--repo", REPOSITORY],
            input=value.encode(),
            check=True,
            stdout=subprocess.DEVNULL,
        )
        print(f"   {name}")


def certificate_values(folder: Path, downloads: Path) -> dict[str, str]:
    since = time.time() - RECENT
    key = private_key(folder)
    request = signing_request(folder, key)
    print(f"\n1. The certificate. The page opens now: {CERTIFICATES}")
    print(f'   Choose "{KIND}", then "G2 Sub-CA", then upload this file:')
    print(f"   {request}")
    webbrowser.open(CERTIFICATES)
    with urllib.request.urlopen(INTERMEDIATE, timeout=30) as answer:
        intermediate = answer.read()

    def usable(path: Path) -> tuple[x509.Certificate, x509.Certificate]:
        certificate = read_certificate(path, key)
        return certificate, chain(certificate, intermediate)

    certificate, above = ask_for("*.cer", downloads, since, usable)
    password = secrets.token_hex(24)
    print(f"   Good, it is valid until {certificate.not_valid_after_utc:%F}.")
    return {
        "APPLE_CERTIFICATE_P12": base64.b64encode(
            packed(key, certificate, above, password)
        ).decode(),
        "APPLE_CERTIFICATE_PASSWORD": password,
    }


def notary_values(downloads: Path) -> dict[str, str]:
    since = time.time() - RECENT
    print(f"\n2. The key for the notary. The page opens now: {KEYS}")
    print(
        '   "Team Keys", make one with the access "Developer", download it (once only).'
    )
    webbrowser.open(KEYS)
    key_id, text = ask_for("AuthKey_*.p8", downloads, since, read_key)
    return {
        "APPLE_API_KEY_P8": text,
        "APPLE_API_KEY_ID": key_id,
        "APPLE_API_ISSUER_ID": ask_issuer(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--renew", action="store_true", help="only a new certificate")
    parser.add_argument("--folder", type=Path, default=Path.home() / "kt-apple")
    parser.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    args = parser.parse_args(argv)
    subprocess.run(["gh", "auth", "status"], check=True, stdout=subprocess.DEVNULL)
    if args.renew:
        for old in args.folder.glob("developer-id.*"):
            old.unlink()
    args.folder.mkdir(mode=0o700, parents=True, exist_ok=True)

    values = certificate_values(args.folder, args.downloads)
    if not args.renew:
        values |= notary_values(args.downloads)
    print(f"\n3. Into the secrets of {REPOSITORY}:")
    hand_over(values)
    print(
        f"\nDone. Keep {args.folder / 'developer-id.key'} and the two downloaded files in a "
        "password manager, then delete them here."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
