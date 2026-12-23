"""Response headers for serving files whose content the app does not control."""

_DOCUMENT_TYPES = frozenset(
    {
        "text/html",
        "application/xhtml+xml",
        "image/svg+xml",
        "text/xml",
        "application/xml",
    }
)


def untrusted_content_headers(media_type: str) -> dict[str, str]:
    """Headers that keep a served file from running script in the app's origin.

    Document types open in an opaque-origin sandbox; every type is served as
    declared, never sniffed into another one.
    """
    headers = {"X-Content-Type-Options": "nosniff"}
    if media_type.split(";", 1)[0].strip().lower() in _DOCUMENT_TYPES:
        headers["Content-Security-Policy"] = "sandbox; script-src 'none'"
    return headers
