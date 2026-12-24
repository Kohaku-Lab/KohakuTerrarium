/** What KT adds to the words of another creature about its turn, in the language of the reader. */

const NOTE =
  /(^|\n)\[Note: the sender (?:(finished this turn without)|did not finish) [^\n]*?\]\s*$/
const WHY = /It (failed|was stopped|was interrupted)(?:: )?([^\n]*?)\.?\]\s*$/
const KEYS = { failed: "failed", "was stopped": "stopped", "was interrupted": "interrupted" }

/** `text` with such a note at its end in words of `t`. */
export function readableNote(text, t) {
  const note = NOTE.exec(text || "")
  if (!note) return text || ""
  const [, reason, why] = WHY.exec(note[0]) || []
  const key = note[2] ? "nothing" : KEYS[reason] || "interrupted"
  return text.slice(0, note.index) + note[1] + t(`chat.row.sender.${key}`, { why: why || "" })
}
