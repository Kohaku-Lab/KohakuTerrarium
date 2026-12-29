"""What an agent outside KT calls, from any address.

Its invitation or key is checked there (``api/link/keys.py``): a code has 80 random bits and
lets one agent in, once, within ten minutes; a key has 256. No check of an address, a page
or a login stands in front of them.
"""

LINK_PATHS: tuple[str, ...] = (
    "/api/link/join",
    "/api/link/call",
    "/api/link/kt-link.py",
)
