"""A source of models that answers from lists, when its gates let it."""

import asyncio

PRESET = {"name": "p", "provider": "acme", "model": "p", "available": True}


def row(model: str, **more) -> dict:
    preset = {"provider": "acme", "name": model, "model": model}
    return {"id": model, "name": model, "has_preset": False, "preset": preset, **more}


class Source:
    """``lists``: by provider its answer, or an error. ``now`` False: the presets are a
    server's, so they come later."""

    def __init__(self, now=True, **lists):
        self.now, self.lists = now, lists
        self.gates = {name: asyncio.Event() for name in lists}
        self.asked: list[tuple] = []
        self.saved: list[str] = []
        self.save_error: Exception | None = None
        self.names_error: Exception | None = None

    def open(self) -> "Source":
        for gate in self.gates.values():
            gate.set()
        return self

    def presets_now(self):
        return [PRESET] if self.now else None

    async def presets(self):
        return [PRESET]

    async def providers(self):
        if self.names_error:
            raise self.names_error
        return [{"name": name} for name in self.lists]

    async def offered(self, provider, **how):
        self.asked.append((provider, *[key for key, on in how.items() if on]))
        await self.gates[provider].wait()
        answer = self.lists[provider]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, dict):
            return answer["new" if how.get("revalidate") else "old"]
        return {"models": answer}

    async def save(self, preset):
        if self.save_error:
            raise self.save_error
        self.saved.append(preset["name"])
