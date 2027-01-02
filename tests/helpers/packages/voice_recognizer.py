"""A package whose browser recognizer answers as the test sets in the page.

The dashboard loads the entry when the recognizer is first needed; the test
steers it through ``window.__qaAsr``: ``{text}`` answers whole recordings and
``{fail: true}`` fails them. Without a text ``recognize`` answers ``dictated``,
or ``the quagga is here`` when ``Quagga`` is among the words it was given. Live
dictation previews ``partial`` (default ``listening``) as blocks arrive and, once
``audio`` has ended, answers ``final`` (default ``the quagga streamed`` with the
word ``Quagga``, else ``streamed words``); ``liveFail`` fails the live pass alone.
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
  const recognize = async ({ words = [] }) => {
    const answer = window.__qaAsr ?? {}
    if (answer.fail) throw new Error("the recognizer failed")
    return answer.text ?? (words.includes("Quagga") ? "the quagga is here" : "dictated")
  }
  const live = async ({ audio, words = [], preview }) => {
    for await (const chunk of audio) {
      window.__qaHeard = (window.__qaHeard ?? 0) + chunk.length
      const answer = window.__qaAsr ?? {}
      if (answer.fail || answer.liveFail) {
        window.__qaLiveFailed = true
        throw new Error("the live recognizer failed")
      }
      preview(answer.partial ?? "listening")
    }
    const answer = window.__qaAsr ?? {}
    if (answer.fail || answer.liveFail) throw new Error("the live recognizer failed")
    return answer.final ?? (words.includes("Quagga") ? "the quagga streamed" : "streamed words")
  }
  kt.registerVoiceRecognizer("ear", recognize, { live })
}
"""


def install(packages: Path) -> Path:
    """Write the package under ``packages`` and return its folder."""
    root = packages / PACKAGE
    (root / "ui").mkdir(parents=True, exist_ok=True)
    (root / "kohaku.yaml").write_text(MANIFEST, encoding="utf-8")
    (root / "ui" / "index.js").write_text(ENTRY, encoding="utf-8")
    return root
