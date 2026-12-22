""":class:`Sections`: the titled lists, figures and texts the pages and the side panel draw."""

from typing import Any

from kohakutui.ui import KV, Bars, Cell, Field, Node, Stack, Table, Text, Tree

# (key, title or None, kind: tree | kv | table | text | fields | spec | bars, payload); fields: a
# list of {"name", "label", "options", "value"} select controls; spec: (version, component),
# drawn again when the version changes (only as the last section: it is added at the end)
Section = tuple[str, str | None, str, Any]


def _spec(kind: str, payload: Any) -> Any:
    match kind:
        case "tree":
            return Tree(items=payload)
        case "kv":
            return KV(fields=payload)
        case "table":
            columns, rows = payload
            return Table(columns=columns, rows=rows)
        case "spec":
            return payload[1]
        case "bars":
            return Bars(**payload)
    return Text(str(payload), tone="faint")


def _update(node: Node, kind: str, payload: Any) -> None:
    match kind:
        case "tree":
            node.update(items=payload)
        case "kv":
            node.update(fields=payload)
        case "table":
            columns, rows = payload
            node.update(columns=columns, rows=rows)
        case "bars":
            node.update(**payload)
        case _:
            node.update(value=str(payload))


class Sections:
    """Titled bodies under ``parent``. While the same sections (keys and kinds) are shown,
    their nodes are updated in place, so a list keeps its cursor while its entries tick.
    """

    def __init__(self, parent: Node, spaced: bool = True, celled: bool = False):
        """``spaced``: a blank line above every title but the first (a document already
        puts one between its nodes). ``celled``: lists and fields sit in a cell each, where a
        document draws which one has the keys."""
        self.parent = parent
        self.celled = celled
        self.spaced = spaced
        # [key, kind, title node or None, body node, last (title, payload), body's cell or None]
        self._shown: list[list[Any]] = []
        # field node id → its name, for the change events of "fields" sections
        self.fields: dict[int, str] = {}
        self._field_nodes: dict[str, Node] = {}

    def trees(self) -> set[int]:
        return {s[3].id for s in self._shown if s[1] == "tree"}

    def first(self) -> Node | None:
        """The first list or field, where a page's keys start."""
        for _, kind, _, body, (_, payload), _ in self._shown:
            if kind == "tree":
                return body
            if kind == "fields" and payload:
                return self._field_nodes[payload[0]["name"]]
        return None

    def field_node(self, name: str) -> Node | None:
        return self._field_nodes.get(name)

    def show(self, sections: list[Section]) -> None:
        layout = [(key, kind, title is None) for key, title, kind, _ in sections]
        if layout != [(s[0], s[1], s[2] is None) for s in self._shown]:
            self._rebuild(sections)
            return
        for i, (shown, (_, title, kind, payload)) in enumerate(
            zip(self._shown, sections)
        ):
            if (title, payload) == shown[4]:
                continue
            if shown[2] is not None:
                shown[2].update(value=self._title(title or "", i))
            if kind == "fields":
                for f in payload:
                    node = self._field_nodes.get(f["name"])
                    if node is not None:
                        node.update(value=f["value"])
            elif kind == "spec":
                if payload[0] != shown[4][1][0]:
                    shown[3].remove()
                    shown[3] = self.parent.add(payload[1])
            else:
                _update(shown[3], kind, payload)
            shown[4] = (title, payload)

    def clear(self) -> None:
        self._rebuild([])

    def _title(self, title: str, index: int) -> str:
        return f"\n{title}" if self.spaced and index > 0 else title

    def _rebuild(self, sections: list[Section]) -> None:
        for shown in self._shown:
            if shown[2] is not None:
                shown[2].remove()
            (shown[5] or shown[3]).remove()
        self._shown = []
        self.fields.clear()
        self._field_nodes.clear()
        for i, (key, title, kind, payload) in enumerate(sections):
            header = None
            if title is not None:
                header = self.parent.add(Text(self._title(title, i), bold=True))
            cell = None
            if self.celled and kind in ("tree", "fields"):
                cell = self.parent.add(Cell(role="output"))
            parent = cell or self.parent
            if kind == "fields":
                body = parent.add(Stack())
                for f in payload:
                    spec = Field(
                        control="select",
                        label=f["label"],
                        options=f["options"],
                        value=f["value"],
                    )
                    node = body.add(spec)
                    self.fields[node.id] = f["name"]
                    self._field_nodes[f["name"]] = node
            else:
                body = parent.add(_spec(kind, payload))
            self._shown.append([key, kind, header, body, (title, payload), cell])
