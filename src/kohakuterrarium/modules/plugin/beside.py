"""Count what an agent that a plugin runs beside a creature uses, for the creature."""

import uuid
from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.token_ledger import TOKEN_FIELDS, ledger_for
from kohakuterrarium.llm.cost import COST_FIELDS, identity, selector_of
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.plugin.usage import record_row

_USED = (*TOKEN_FIELDS, *COST_FIELDS)
_CHILD = {
    "prompt": "prompt_tokens",
    "completion": "completion_tokens",
    "cached": "cached_tokens",
    "total": "total_tokens",
}


class SpentBeside(BaseOutputModule):
    """Adds what ``agent`` and its sub-agents use to the totals of ``host``.

    It is told at the end of each turn, as the usage of a helper called ``name``.
    """

    def __init__(self, agent: Any, host: Any, name: str) -> None:
        super().__init__()
        self._agent = agent
        self._host = host
        self._name = name
        self._children: dict[str, dict[str, Any]] = {}
        # What was told so far, of the agent under "" and of each sub-agent.
        self._told: dict[str, dict[str, float]] = {}

    async def write(self, content: str) -> None:
        """What it says is not counted."""

    async def on_processing_end(self) -> None:
        self._tell()

    async def _on_stop(self) -> None:
        self._tell()

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict[str, Any]
    ) -> None:
        if activity_type == "subagent_token_update":
            self._children[str(metadata.get("job_id") or "helper")] = metadata

    def _tell(self) -> None:
        llm = self._agent.llm
        model = {"llm_name": selector_of(llm), "model": identity(llm)[1]}
        self._tell_new("", ledger_for(self._agent).totals(), model)
        children, self._children = self._children, {}
        for job, row in children.items():
            used = row | {name: row.get(named) or 0 for name, named in _CHILD.items()}
            self._tell_new(job, used, {name: row.get(name) or "" for name in model})

    def _tell_new(
        self, job: str, used: Mapping[str, Any], model: Mapping[str, str]
    ) -> None:
        now = {name: used.get(name) or 0 for name in _USED}
        before = self._told.get(job, {})
        # A sub-agent that is continued counts from zero again.
        if now["total"] < before.get("total", 0):
            before = {}
        self._told[job] = now
        new = {name: max(0, now[name] - before.get(name, 0)) for name in _USED}
        if not any(new.values()):
            return
        counts = {named: new.pop(name) for name, named in _CHILD.items()}
        record_row(
            self._host,
            {
                "subagent": self._name,
                "job_id": f"usage_{uuid.uuid4().hex}",
                **counts,
                **model,
                **new,
            },
        )


__all__ = ["SpentBeside"]
