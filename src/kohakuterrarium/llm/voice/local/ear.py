"""The process that hears: it holds one model and answers one recording after the other.

``python ear.py ENGINE_FOLDER``. It imports nothing of KT. Each request is a line of
JSON, ``{"model", "words", "language", "samples"}``, and behind it that many samples of
32 bit; each answer is a line, ``{"text"}`` or ``{"error"}``. It ends when its input does,
also in the middle of a recording: KT is gone then, however it ended.
"""

import array
import json
import os
import queue
import sys
import threading


class Ear:
    """The model that is loaded, by the file it came from."""

    def __init__(self, engine):
        self.engine = engine
        self.path = None
        self.session = None

    def load(self, path):
        """Load the model at ``path`` where it runs fastest, else on the processor."""
        if path == self.path:
            return
        self.session = self.path = None
        self.session = self._session(path, os.environ.get("KT_VOICE_BACKEND") or "auto")
        self.path = path

    def _session(self, path, backend):
        # More threads than this only take turns.
        threads = min(8, max(2, (os.cpu_count() or 4) // 2))
        try:
            model = self.engine.Model(path, backend=backend)
            return model.session(n_threads=threads)
        except self.engine.TranscribeError:
            if backend == "cpu":
                raise
        return self._session(path, "cpu")

    def hear(self, asked, samples):
        self.load(asked["model"])
        said = {"vocabulary": asked["words"]} if asked["words"] else {}
        language = asked["language"]
        try:
            return self._run(samples, language or None, said)
        except (self.engine.UnsupportedRequest, self.engine.NotImplementedByModel):
            # A model that does not know the language, or takes no words.
            return self._run(samples, None, {})

    def _run(self, samples, language, said):
        return self.session.run(samples, language=language, **said).text


def read(asks, waiting):
    """Put every request into ``waiting``; end the process when there is nobody to ask."""
    while line := asks.readline():
        asked = json.loads(line)
        samples = array.array("f")
        size = asked["samples"] * samples.itemsize
        sound = asks.read(size)
        if len(sound) < size:
            break
        samples.frombytes(sound)
        waiting.put((asked, samples))
    os._exit(0)


def main():
    # In place of the folder of this file.
    sys.path[0] = sys.argv[1]
    # What the engine prints must not stand between the answers.
    tells = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    engine = __import__("transcribe_cpp")
    ear = Ear(engine)
    waiting = queue.SimpleQueue()
    threading.Thread(target=read, args=(sys.stdin.buffer, waiting), daemon=True).start()
    while True:
        asked, samples = waiting.get()
        try:
            answer = {"text": ear.hear(asked, samples)}
        except Exception as exc:
            answer = {"error": f"{type(exc).__name__}: {exc}"}
        tells.write(json.dumps(answer).encode("utf-8") + b"\n")
        tells.flush()


if __name__ == "__main__":
    main()
