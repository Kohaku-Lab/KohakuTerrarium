"""A page too long to show whole: dialogs, then its main part, then the controls around it."""

from dataclasses import replace

from kohakuterrarium.browser.page.snapshot import (
    INTERACTIVE_ROLES,
    Node,
    Rendered,
    filter_interactive,
    lines_of,
    refs_of,
    text_of,
    walk,
)

# Characters for the controls around the main part, and for the headings further on.
AROUND_CHARS = 1500
HEADINGS_CHARS = 400
# So many of one kind in a row are listed, then their number.
RUN_SHOWN = 6
# A part is the main one while it holds this share of what the part around it holds.
MAIN_SHARE = 0.8
LANDMARK_SHARE = 0.3
LINK_WEIGHT = 0.4
ASIDE_ROLES = frozenset({"banner", "complementary", "contentinfo", "navigation"})
DIALOG_ROLES = frozenset({"alertdialog", "dialog"})


def long_view(nodes: list[Node], limit: int) -> Rendered:
    """At most about ``limit`` characters of a page ``tidy`` has gone over.

    What it leaves out it says itself, with the line at which ``render`` goes on.
    """
    dialogs = _dialogs(nodes)
    main = _main(nodes, dialogs)
    around = _within(lines_of(_around(nodes, [*main, *dialogs])), AROUND_CHARS)
    apart = {id(node) for node, _, _ in walk(dialogs)}
    every = lines_of(nodes)
    places = {id(node): i for i, (_, node) in enumerate(every, 1)}
    text: list[str] = []
    kept: list[tuple[str, Node]] = []
    room = limit - sum(len(line) + 1 for line, _ in around)
    for lines, share in (
        (lines_of(dialogs), room // 2),
        ([line for line in lines_of(main) if id(line[1]) not in apart], room),
    ):
        fit = _within(lines, min(share, room))
        room -= sum(len(line) + 1 for line, _ in fit)
        kept += fit
        text += [line for line, _ in fit]
        if rest := lines[len(fit) :]:
            text.append(_goes_on(places[id(rest[0][1])], rest))
    if around:
        text += ["Around it, only what can be used:", *(line for line, _ in around)]
    refs = refs_of(node for _, node in [*kept, *around])
    return Rendered("\n".join(text), len(every), 0, 0, refs)


def _goes_on(line: int, rest: list[tuple[str, Node]]) -> str:
    said = f"… {len(rest)} more lines: browser_snapshot with start={line} goes on here"
    names, used = [], 0
    for _, node in rest:
        name = text_of(node) if node.role == "heading" else ""
        if not name:
            continue
        used += len(name) + 4
        if used > HEADINGS_CHARS:
            names.append("…")
            break
        names.append(f'"{name}"')
    if names:
        said += (
            f", with query=<heading> it reads one part. Headings: {', '.join(names)}"
        )
    return said


def _within(lines: list[tuple[str, Node]], room: int) -> list[tuple[str, Node]]:
    kept = []
    for line, node in lines:
        room -= len(line) + 1
        if room < 0:
            break
        kept.append((line, node))
    return kept


def _dialogs(nodes: list[Node]) -> list[Node]:
    """The outermost dialogs, in page order."""
    found = []
    for node in nodes:
        found += [node] if node.role in DIALOG_ROLES else _dialogs(node.children)
    return found


def _weight(node: Node, sizes: dict[int, float]) -> float:
    """How much there is to read in ``node``; text of links counts less, what is aside nothing."""
    if node.role in ASIDE_ROLES | DIALOG_ROLES or node.kind == "prop":
        size = 0.0
    else:
        own = len(node.name or "") + len(node.value or "")
        if node.role in INTERACTIVE_ROLES:
            own *= LINK_WEIGHT
        inner = sum(_weight(child, sizes) for child in node.children)
        # a name often repeats what stands inside
        size = max(own, inner)
    sizes[id(node)] = size
    return size


def _main(nodes: list[Node], dialogs: list[Node]) -> list[Node]:
    """The part to read: the page's ``main``, or the innermost one that holds most of it."""
    sizes: dict[int, float] = {}
    apart = {id(node) for node in dialogs}
    page = root = Node(role="generic", children=nodes)
    total = _weight(root, sizes)
    marked = [node for node, _, _ in walk(nodes) if node.role == "main"]
    if len(marked) == 1 and sizes.get(id(marked[0]), 0) >= LANDMARK_SHARE * total:
        root = marked[0]
    while True:
        inner = [n for n in root.children if n.kind == "element"]
        parts = [n for n in inner if id(n) not in apart]
        best = max(parts, key=lambda n: sizes[id(n)], default=None)
        if best is None or not best.children or best.role in ("table", "grid"):
            break
        if sizes[id(best)] < MAIN_SHARE * max(sizes[id(root)], 1):
            break
        if any(n.role == "heading" for n in root.children):
            break
        root = best
    return nodes if root is page else [root]


def _around(nodes: list[Node], but: list[Node]) -> list[Node]:
    """The controls outside ``but``, without addresses; long runs of them are cut."""
    taken = {id(node) for node in but}

    def rest(level: list[Node]) -> list[Node]:
        return [
            replace(node, children=rest(node.children))
            for node in level
            if id(node) not in taken
        ]

    return _short_runs(_bare(filter_interactive(rest(nodes))))


def _bare(nodes: list[Node]) -> list[Node]:
    return [
        replace(node, children=_bare(node.children))
        for node in nodes
        if node.role != "/url"
    ]


def _short_runs(nodes: list[Node]) -> list[Node]:
    out: list[Node] = []
    start = 0
    while start < len(nodes):
        role = nodes[start].role
        end = start
        while end < len(nodes) and nodes[end].role == role:
            end += 1
        run = nodes[start:end]
        shown = run if len(run) <= RUN_SHOWN + 1 else run[:RUN_SHOWN]
        out += [replace(node, children=_short_runs(node.children)) for node in shown]
        if len(shown) < len(run):
            more = f"… {len(run) - len(shown)} more ({role})"
            out.append(Node(kind="text", role="text", value=more))
        start = end
    return out
