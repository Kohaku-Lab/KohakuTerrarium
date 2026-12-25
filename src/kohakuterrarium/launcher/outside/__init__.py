"""How KT reaches the outside: with the proxy and the certificates of the system.

``proxies`` finds the proxy for an address (``pac`` and ``desktop`` ask the system),
``trust`` the certificates, ``programs`` hands both to programs that KT starts,
``fetch`` is the launcher's own way to a file and ``told`` says what stood in the way.
``utils/outside`` has the HTTP clients of everything above the launcher.
"""
