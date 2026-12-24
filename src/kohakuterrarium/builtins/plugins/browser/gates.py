"""Per-call gates of the ``browser`` plugin: the sandbox link and the host-resources rule."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.policy import EVERYTHING, Reach
from kohakuterrarium.terrarium.creature.host_resources import host_resources_allowed

NETWORK_POLICY = "network_policy"
WRITE_POLICY = "write_policy"
CONFINEMENT_REFUSAL = (
    "the browser cannot start: the sandbox requires OS-level confinement "
    "(os_enforce=require) and Chromium cannot run under the sandbox's "
    "subprocess confinement"
)
CONFINEMENT_NETWORK_REFUSAL = (
    "the sandbox requires OS-level confinement (os_enforce=require), which "
    "Chromium cannot run under: every browser connection is refused, and the "
    "browser closes at its next call"
)

Services = dict[str, Any]


class SandboxLink:
    """The sandbox's policy services as the browser's network and file-write checks.

    Every answer reads the services in force at that moment: ``live``
    returns the host's current runtime services, or ``None`` when no host is
    reachable; then the services last given to ``bind`` stand in. ``check``
    is what the proxy consults for every connection and every re-judge, and
    refuses them all while OS confinement is required; ``check_write``
    judges a download path.
    """

    def __init__(self, live: Callable[[], Services | None] | None = None) -> None:
        self._live = live
        self._bound: Services = {}

    def bind(self, services: Services | None) -> None:
        """Keep one tool call's ``services`` for when no host is reachable."""
        self._bound = dict(services or {})

    def services(self) -> Services:
        """The runtime services in force now."""
        live = self._live() if self._live is not None else None
        return self._bound if live is None else live

    @property
    def policy(self) -> Any:
        """The sandbox's ``network_policy`` service now; ``None`` without a sandbox."""
        return self.services().get(NETWORK_POLICY)

    def check(self, host: str, port: int) -> str | None:
        """Why the sandbox refuses ``host:port``, or ``None`` to allow it.

        While the sandbox requires OS confinement every connection is refused.
        """
        policy = self.policy
        if policy is None:
            return None
        if getattr(policy, "requires_os_confinement", False):
            return CONFINEMENT_NETWORK_REFUSAL
        return policy.check(host, port)

    def reach(self) -> Reach:
        """What else than the web opens: everything, in a sandbox only what it opens."""
        policy = self.policy
        if policy is None:
            return EVERYTHING
        return Reach(own_servers=bool(getattr(policy, "opens_own_servers", False)))

    def check_write(self, path: Path) -> str | None:
        """Why the sandbox refuses writing ``path``, or ``None`` to allow it."""
        policy = self.services().get(WRITE_POLICY)
        return None if policy is None else policy.check(path)

    @property
    def limits(self) -> bool:
        """Whether the sandbox has network rules of its own for this creature."""
        return self.policy is not None and getattr(self.policy, "judges_hosts", True)

    @property
    def requires_confinement(self) -> bool:
        """Whether the sandbox demands kernel confinement for every process."""
        return bool(getattr(self.policy, "requires_os_confinement", False))


def restricted(source: Any) -> bool:
    """Whether the creature behind ``source`` gets only the bundled Chromium and public addresses."""
    return not host_resources_allowed(source)


def host_resource_refusal(options: BrowserOptions, source: Any) -> str | None:
    """Why ``options`` are refused for the creature behind ``source``, or ``None``.

    Where host resources are off, only a headless browser with a throwaway
    profile and the bundled Chromium is allowed, and no secret (a server
    environment variable) may be configured.
    """
    if host_resources_allowed(source):
        return None
    used = [
        label
        for label, on in (
            ("headless: false", not options.headless),
            ("profile_dir", options.profile_dir is not None),
            ("executable_path", options.executable_path is not None),
            ("channel", options.channel is not None),
            ("secrets", bool(options.secrets)),
        )
        if on
    ]
    if not used:
        return None
    return (
        "this creature may not use host resources here, so the browser runs only "
        "headless with a throwaway profile, the bundled Chromium and no secrets; "
        "refused options: " + ", ".join(used)
    )
