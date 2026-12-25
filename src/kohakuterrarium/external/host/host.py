"""``ExternalHost``: the services KT gives an external creature's harness.

Assembled from per-concern parts; ``creature.host`` is the instance a
subclass uses inside its hooks.
"""

from typing import Any

from kohakuterrarium.external.host.output import HostOutputMixin
from kohakuterrarium.external.host.policy import HostPolicyMixin
from kohakuterrarium.external.host.prompt import HostPromptMixin
from kohakuterrarium.external.host.tools import HostToolsMixin
from kohakuterrarium.external.host.waiting import HostWaitMixin


class ExternalHost(
    HostOutputMixin,
    HostToolsMixin,
    HostPolicyMixin,
    HostPromptMixin,
    HostWaitMixin,
):
    """Prompt, tools, sub-agents, policy, approvals and output sinks for a harness."""

    def __init__(self, creature: Any) -> None:
        self.creature = creature
        self._init_output_state()
        self._init_tools_state()
        self._init_wait_state()
        self._init_policy_state()

    @property
    def session_store(self) -> Any:
        """The creature's session store, or ``None`` when it is not persisted."""
        return self.creature.session_store

    def supports(self, interface: str) -> bool:
        """Whether the creature declares ``interface``."""
        return interface in self.creature.interfaces
