"""An output that keeps text and activities in the one order a client sees them."""

from kohakuterrarium.testing.output import OutputRecorder


class ShownInOrder(OutputRecorder):
    """Records text and activities in the one order a client sees them."""

    def __init__(self):
        super().__init__()
        self.order: list[tuple[str, object]] = []

    async def write_stream(self, chunk):
        await super().write_stream(chunk)
        self._text(chunk)

    async def write(self, content):
        await super().write(content)
        self._text(content)

    def _text(self, chunk):
        if self.order and self.order[-1][0] == "text":
            chunk = self.order.pop()[1] + chunk
        self.order.append(("text", chunk))

    def on_activity(self, activity_type, detail):
        super().on_activity(activity_type, detail)
        self.order.append((activity_type, {}))

    def on_activity_with_metadata(self, activity_type, detail, metadata):
        super().on_activity(activity_type, detail)
        self.order.append((activity_type, dict(metadata)))

    def kinds(self, *wanted):
        return [kind for kind, _ in self.order if kind in wanted]

    def conversation(self, *activities):
        """Text and the named activities; text cut by nothing named is one piece."""
        rows = []
        for kind, value in self.order:
            if kind == "text" and rows and rows[-1][0] == "text":
                rows[-1] = ("text", rows[-1][1] + value)
            elif kind == "text" or kind in activities:
                rows.append((kind, value))
        return rows

    def waiting(self):
        """Every waiting list published, as (kind, from, preview) rows."""
        return [
            [(w["kind"], w.get("from", ""), w["preview"]) for w in meta["waiting"]]
            for kind, meta in self.order
            if kind == "event_queue"
        ]
