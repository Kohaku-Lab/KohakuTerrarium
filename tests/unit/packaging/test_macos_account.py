"""``packaging/desktop/macos/account.py``: what reaches the secrets can sign the app.

A stand-in for Apple issues the certificates. The faults it catches: a certificate of the
wrong kind, of another request or of the older authority is stored and the release fails
months later; the ``.p12`` lacks the certificate above; a private value is printed.
"""

import base64
import subprocess
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from tests.helpers.scripts import load_script

account = load_script("packaging/desktop/macos/account.py")

ISSUER = "57246542-96fe-1a63-e053-0824d011072a"
KEY_TEXT = "-----BEGIN PRIVATE KEY-----\nnotary-secret\n-----END PRIVATE KEY-----"


def named(text):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])


class Apple:
    """An authority and its page: gives certificates for uploaded requests."""

    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.name = named("Developer ID Certification Authority")
        self.own = self.issue(self.name, self.key.public_key(), 900)

    def issue(self, subject, public_key, days):
        now = datetime.now(timezone.utc)
        return (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(self.name)
            .public_key(public_key)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(1))
            .not_valid_after(now + timedelta(days))
            .sign(self.key, hashes.SHA256())
        )

    def answer(
        self, request, kind="Developer ID Application: Somebody (ABCDE12345)", days=365
    ):
        asked = x509.load_pem_x509_csr(request.read_bytes())
        return der(self.issue(named(kind), asked.public_key(), days))


def der(certificate):
    return certificate.public_bytes(serialization.Encoding.DER)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """Apple's pages, a download folder and a ``gh`` that remembers what it was given."""
    apple, stored = Apple(), {}
    downloads = tmp_path / "Downloads"
    downloads.mkdir()

    def run(command, input=None, **_):
        if command[:3] == ["gh", "secret", "set"]:
            stored[command[3]] = input.decode()
        return subprocess.CompletedProcess(command, 0)

    class Page:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def read(self):
            return der(apple.own)

    monkeypatch.setattr(account.subprocess, "run", run)
    monkeypatch.setattr(account.webbrowser, "open", lambda url: True)
    monkeypatch.setattr(account.urllib.request, "urlopen", lambda *a, **k: Page())
    return apple, stored, downloads, tmp_path / "kt-apple"


def answers(monkeypatch, *steps):
    """At each question the owner does something and presses Enter or types."""
    waiting = iter(steps)

    def asked(_question):
        step = next(waiting)
        return step() or "" if callable(step) else step

    monkeypatch.setattr("builtins.input", asked)


def test_the_secrets_hold_a_certificate_that_can_sign(desk, monkeypatch, capsys):
    apple, stored, downloads, folder = desk
    request = folder / "developer-id.certSigningRequest"
    other = Apple()

    def download(name, content):
        return lambda: (downloads / name).write_bytes(content()) and None

    answers(
        monkeypatch,
        "",
        download(
            "a.cer", lambda: apple.answer(request, "Apple Distribution: Somebody")
        ),
        lambda: (downloads / "a.cer").unlink(),
        download("b.cer", lambda: other.answer(request)),
        lambda: (downloads / "b.cer").unlink(),
        download("c.cer", lambda: apple.answer(request)),
        download("AuthKey_ABC1234567.p8", lambda: KEY_TEXT.encode()),
        "not an issuer",
        ISSUER.upper(),
    )
    account.main(["--folder", str(folder), "--downloads", str(downloads)])

    key, certificate, above = pkcs12.load_key_and_certificates(
        base64.b64decode(stored["APPLE_CERTIFICATE_P12"]),
        stored["APPLE_CERTIFICATE_PASSWORD"].encode(),
    )
    assert (
        key.public_key().public_numbers() == certificate.public_key().public_numbers()
    )
    certificate.verify_directly_issued_by(above[0])
    assert stored["APPLE_API_KEY_P8"] == KEY_TEXT
    assert stored["APPLE_API_KEY_ID"] == "ABC1234567"
    assert stored["APPLE_API_ISSUER_ID"] == ISSUER
    signing = load_script("packaging/desktop/macos/signing.py")
    assert signing.read_account(stored) is not None

    said = capsys.readouterr().out
    assert "Apple Distribution" in said and "G2 Sub-CA" in said
    for private in ("notary-secret", stored["APPLE_CERTIFICATE_PASSWORD"]):
        assert private not in said


def test_a_certificate_of_another_request_is_refused(tmp_path):
    folder = tmp_path / "kt-apple"
    folder.mkdir()
    key = account.private_key(folder)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    request = account.signing_request(elsewhere, account.private_key(elsewhere))
    given = tmp_path / "x.cer"
    given.write_bytes(Apple().answer(request))
    with pytest.raises(account.NotUsable, match="another request"):
        account.read_certificate(given, key)


def test_a_second_run_goes_on_with_the_same_key(tmp_path):
    first = account.private_key(tmp_path)
    again = account.private_key(tmp_path)
    assert first.private_numbers() == again.private_numbers()
