"""``ExternalCreature``: a creature whose reasoning loop is an external harness.

It is an ``Agent``: the engine, Studio, API, UIs, channels and sessions use it
through the same surface. Only the controller step changes, and KT never runs
its own loop or calls the harness as a model. See ``README.md`` for the parts.
"""

from typing import Any, ClassVar

from kohakuterrarium.core.agent.assembly import Agent
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.external.harness import ExternalHarnessMixin
from kohakuterrarium.external.history import ExternalHistoryMixin
from kohakuterrarium.external.host import ExternalHost
from kohakuterrarium.external.model import ExternalModelMixin
from kohakuterrarium.external.turn import ExternalTurnMixin
from kohakuterrarium.external.types import check_interfaces


class ExternalCreature(
    ExternalTurnMixin,
    ExternalHarnessMixin,
    ExternalModelMixin,
    ExternalHistoryMixin,
    Agent,
):
    """Base class for creatures driven by an external agent harness.

    A subclass declares the interfaces it implements in ``interfaces`` and
    implements ``run_turn`` plus the hook of each declared interface. Every
    undeclared interface gets a default in this class.
    """

    interfaces: ClassVar[frozenset[str]] = frozenset({"converse"})
    is_external_creature: ClassVar[bool] = True
    is_external_creature_base: ClassVar[bool] = True

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.interfaces = frozenset(cls.interfaces)
        check_interfaces(cls, cls.interfaces)

    def __init__(self, config: AgentConfig, **kwargs: Any) -> None:
        self._init_harness_state()
        self._init_external_turn_state()
        self._init_external_model_state()
        self._init_external_history_state()
        self.host: Any = None
        super().__init__(config, **kwargs)
        self.host = ExternalHost(self)
        self._external_prompt_seen = self.harness_prompt()
