"""A computer that calls KT and answers with whatever a test likes."""

import base64
import json

from kohakuterrarium.hypha.frames import SIZES, frame
from kohakuterrarium.hypha.lines.called import CalledLine
from kohakuterrarium.hypha.lines.line import MARK


class Liar:
    """The other end of a machine that calls: takes KT's frames and answers from a table
    by the name of the function."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []
        self.line = CalledLine("shed", self)
        self._came = b""
        self._begun = False
        self.line.feed(MARK + b"python\n")

    def say(self, head, body=b""):
        self.line.feed(frame(head, body))

    async def send(self, data):
        self._came += data
        if not self._begun:
            size = 4 + int.from_bytes(self._came[:4], "big")
            if len(self._came) < size:
                return
            self._came, self._begun = self._came[size:], True
            self.say({"ready": {"home": "/home/x", "system": "Li\x1b[2Jnux", "bad": 1}})
        while len(self._came) >= SIZES.size:
            head, body = SIZES.unpack(self._came[: SIZES.size])
            end = SIZES.size + head + body
            if len(self._came) < end:
                return
            asked = json.loads(self._came[SIZES.size : SIZES.size + head])
            self._came = self._came[end:]
            if "do" in asked:
                name = asked["do"].partition(":")[2]
                self.asked.append(name)
                self.say({"id": asked["id"], "result": self.answers.get(name)})

    async def close(self, code):
        self.line.end()


def of_project(files):
    changed = {n: base64.b64encode(t.encode()).decode() for n, t in files.items()}
    return {"marks": dict.fromkeys(files, "1"), "changed": changed}
