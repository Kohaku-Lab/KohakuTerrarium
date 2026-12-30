"""A package whose browser recognizer answers as the test sets in the page.

The dashboard loads the entry when the recognizer is first needed; the test
steers it through ``window.__qaAsr``: ``{text}`` answers, ``{fail: true}`` fails.
Without a text it answers ``dictated``, or ``the quagga is here`` when ``Quagga``
is among the words it was given.
"""

from pathlib import Path

PACKAGE = "kt-qa-asr"
RECOGNIZER = "ear"
LABEL = "QA Ear"
SELECTOR = f"ext:{PACKAGE}/{RECOGNIZER}"

MANIFEST = f"""name: {PACKAGE}
version: 0.1.0
ui:
  sdk: ">=1.3,<2"
  entry: ui/index.js
  contributes:
    - kind: voice-recognizer
      id: {RECOGNIZER}
      label: {LABEL}
"""

ENTRY = """export default (kt) => {
  kt.registerVoiceRecognizer("ear", async ({ words = [] }) => {
    const answer = window.__qaAsr ?? {}
    if (answer.fail) throw new Error("the recognizer failed")
    return answer.text ?? (words.includes("Quagga") ? "the quagga is here" : "dictated")
  })
}
"""


def install(packages: Path) -> Path:
    """Write the package under ``packages`` and return its folder."""
    root = packages / PACKAGE
    (root / "ui").mkdir(parents=True, exist_ok=True)
    (root / "kohaku.yaml").write_text(MANIFEST, encoding="utf-8")
    (root / "ui" / "index.js").write_text(ENTRY, encoding="utf-8")
    return root
