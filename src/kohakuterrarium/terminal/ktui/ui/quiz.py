"""kt.ui ``quiz``: one question, answered once."""

from kohakutui.ui import Button, Markdown, Stack, Text
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.ui.mount import Box
from kohakuterrarium.terminal.ktui.ui.values import options, rich, text
from kohakuterrarium.terminal.ktui.words import say

GAP = "    "
# options wider than this together stand below each other
ROW = 48


def _quiz(parent: Box, node: dict, scope: dict) -> None:
    ui = parent.ui
    choices = options(node.get("options"), scope)
    key = ui.key(node, scope) if ui is not None else ""
    picked = ui.remembered(key, None) if ui is not None else None
    if picked is not None and picked >= len(choices):
        picked = None  # the tool that drew it changed the options
    labels = [c["label"] for c in choices]
    one_row = sum(map(cell_len, labels)) + (len(GAP) + 2) * len(labels) <= ROW
    box = parent.add(Stack(gap=0))
    box.add(Markdown(source=text(node.get("question"), scope)))
    if picked is None and ui is not None and ui.live:
        rows = [range(len(labels))] if one_row else [[i] for i in range(len(labels))]
        for row in rows:
            segments = [{"label": f"○ {labels[i]}", "value": i} for i in row]
            drawn = box.add(Button(segments=segments, separator=GAP, tone="text"))
            ui.on_select(
                drawn.spec,
                key,
                lambda at: ui.remember(key, at, draw=True),
                "quiz" if one_row else "quiz_row",
            )
        return
    answer = str(node.get("answer"))
    runs = []
    for i, choice in enumerate(choices):
        right = str(choice["value"]) == answer
        # what was answered is coloured only once there is an answer
        tone = "muted"
        if picked is not None and (right or i == picked):
            tone = "ok" if right else "danger"
        mark = "●" if i == picked else "○"
        end = "" if i == len(choices) - 1 else GAP if one_row else "\n"
        runs.append({"text": f"{mark} {choice['label']}{end}", "tone": tone})
    if runs:
        box.add(Text(spans=runs))
    if picked is None:
        return
    ui.settle("answered")
    if str(choices[picked]["value"]) == answer:
        verdict = {"text": say("✓ correct"), "tone": "ok", "bold": True}
    else:
        shown = next((c["label"] for c in choices if str(c["value"]) == answer), answer)
        verdict = {
            "text": say("✗ the answer is {shown}", shown=shown),
            "tone": "danger",
            "bold": True,
        }
    explain = text(node.get("explain"), scope)
    box.add(Text(spans=[verdict, *(rich(f"  {explain}") if explain else [])]))


HANDLERS = {"quiz": _quiz}

__all__ = ["HANDLERS"]
