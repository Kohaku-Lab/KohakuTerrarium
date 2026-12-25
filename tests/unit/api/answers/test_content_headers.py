import pytest

from kohakuterrarium.api.answers.content_headers import untrusted_content_headers


@pytest.mark.parametrize(
    "media_type, is_document",
    [
        ("text/html; charset=utf-8", True),
        ("Application/XHTML+XML", True),
        ("image/svg+xml", True),
        ("text/xml", True),
        ("text/xsl", True),
        ("application/rss+xml", True),
        ("application/xslt+xml", True),
        ("application/pdf", False),
        ("image/png", False),
        ("text/plain", False),
    ],
)
def test_a_file_that_may_run_script_opens_in_a_sandbox(media_type, is_document):
    """Without it a file a creature made could use KT's address with the user's login."""
    headers = untrusted_content_headers(media_type)
    assert ("sandbox" in headers.get("Content-Security-Policy", "")) is is_document
    assert headers["X-Content-Type-Options"] == "nosniff"
