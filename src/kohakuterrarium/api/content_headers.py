"""Response headers for serving files whose content the app does not control."""

# A browser may open every kind of XML as a document, feeds included.
_DOCUMENTS = ("html", "xml", "xsl", "xslt")


def untrusted_content_headers(media_type: str) -> dict[str, str]:
    """Headers that keep a served file from running script in the app's origin.

    Document types open in an opaque-origin sandbox; every type is served as
    declared, never sniffed into another one.
    """
    headers = {"X-Content-Type-Options": "nosniff"}
    kind = media_type.split(";", 1)[0].strip().lower()
    if kind.endswith(_DOCUMENTS):
        headers["Content-Security-Policy"] = "sandbox; script-src 'none'"
    return headers
