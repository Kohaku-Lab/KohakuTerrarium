"""Pictures and files of a message, for an agent that cannot open them where they are."""

import argparse
import base64
import os
import re
from pathlib import Path

from kohakuterrarium.link.client.seats import Place, my_place
from kohakuterrarium.link.client.server import LinkError

# In the folder the agent works in, where its program lets it open files.
_FOLDER = "kt-link-files"


def get_cmd(args: argparse.Namespace) -> None:
    place = my_place(args.as_name)
    for file in args.files:
        print(_brought(place, file), flush=True)


def _brought(place: Place, file: str) -> Path:
    """Copy a file into the own folder; where it is now."""
    piece = place.ask("file", file=file)
    folder = Path.cwd() / _FOLDER / re.sub(r"[^\w.-]", "_", file)
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", piece["name"]).strip(". ") or "file"
    target, part = folder / name, folder / f"{name}.{os.getpid()}.part"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        # So that it is never committed by mistake.
        (folder.parent / ".gitignore").write_text("*\n", encoding="utf-8")
        with open(part, "wb") as kept:
            while data := base64.b64decode(piece["data"]):
                kept.write(data)
                if kept.tell() >= piece["size"]:
                    break
                piece = place.ask("file", file=file, at=kept.tell())
        os.replace(part, target)
    except OSError as exc:
        raise LinkError(
            f"{name} cannot be written into {folder}: {exc.strerror or exc}. Run this in "
            "a folder of yours."
        ) from exc
    finally:
        part.unlink(missing_ok=True)
    return target
