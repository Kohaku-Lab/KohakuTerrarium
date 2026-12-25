"""A small Tk window that writes down all that reaches it: ``small_window.py LOG``."""

import json
import sys
import tkinter
from pathlib import Path

LOG = Path(sys.argv[1])
KINDS = ("<Button>", "<ButtonRelease>", "<B1-Motion>", "<MouseWheel>", "<Key>")


def note(kind: str, **values) -> None:
    with LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps({"kind": kind, **values}, ensure_ascii=False) + "\n")


root = tkinter.Tk()
root.title("Small window")
root.geometry("600x420+700+300")
button = tkinter.Button(root, text="Press me", command=lambda: note("pressed"))
button.place(x=20, y=20, width=160, height=40)
menu = tkinter.Menu(root, tearoff=False)
menu.add_command(label="Chosen entry", command=lambda: note("chosen"))
field = tkinter.Text(root, height=4)
field.place(x=20, y=80, width=560, height=90)
paper = tkinter.Canvas(root, background="#dde6ee")
paper.place(x=20, y=190, width=560, height=210)


def seen(event) -> None:
    note(
        str(event.type),
        x=event.x,
        y=event.y,
        button=str(event.num),
        delta=getattr(event, "delta", 0),
        keys=event.keysym,
        char=event.char,
        text=field.get("1.0", "end-1c"),
    )
    if str(event.type) == "Motion":
        paper.create_oval(
            event.x - 3, event.y - 3, event.x + 3, event.y + 3, fill="red"
        )


for kind in KINDS:
    paper.bind(kind, seen)
field.bind("<KeyRelease>", seen)
root.bind("<FocusIn>", lambda event: note("focus"))
paper.bind("<Button-2>", lambda event: menu.tk_popup(event.x_root, event.y_root))
note("ready", tk=root.tk.call("info", "patchlevel"))
root.mainloop()
