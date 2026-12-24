"""The search engine of ``web_search``, which the address line of a browser opens too."""

from urllib.parse import urlencode

DUCKDUCKGO_HOST = "duckduckgo.com"


def search_page(words: str) -> str:
    """The address of the results for ``words``, as a person sees them."""
    return f"https://{DUCKDUCKGO_HOST}/?{urlencode({'q': words})}"
