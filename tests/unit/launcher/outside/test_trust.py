"""Whose file of certificates KT takes."""

import pytest

from kohakuterrarium.launcher.outside.trust import named_file


@pytest.mark.parametrize(
    "file, taken",
    [
        ("C:\\conda\\Library\\ssl\\cacert.pem", False),
        ("/opt/conda/ssl/cacert.pem", False),
        ("/home/ann/company.pem", True),
    ],
)
def test_in_a_window_of_conda_only_the_file_of_the_user_counts(
    monkeypatch, file, taken
):
    """The mark of conda stays when the user names a file, which was then ignored."""
    monkeypatch.setenv("__CONDA_OPENSSL_CERT_FILE_SET", "1")
    monkeypatch.setenv("SSL_CERT_FILE", file)
    assert bool(named_file()) is taken
