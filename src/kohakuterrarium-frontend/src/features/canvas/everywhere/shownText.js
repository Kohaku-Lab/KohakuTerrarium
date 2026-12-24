/** What a card shows of the text of its pearl. Pure. */

import { plainLine } from "@/features/chat/message/plainText"

// How much of a line may stand before the word that was found in it.
const LEAD = 24

const escaped = (word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")

/**
 * `[{text, hit}]`: the beginning of the text or, when the search found words only in it,
 * the text from the line that has one, with each `hit` a found word.
 */
export function shownText({ kind, excerpt, in_text: words = [] }) {
  const read = kind === "doc" ? plainLine : (text) => text
  if (!words.length) return [{ text: read(excerpt), hit: false }]
  const found = new RegExp(`(${words.map(escaped).join("|")})`, "iu")
  const lines = excerpt.split("\n")
  const from = Math.max(
    0,
    lines.findIndex((line) => found.test(line)),
  )
  const rest = lines.slice(from).join("\n")
  // A word can stand in what plain text leaves out, as in the address of a link.
  const text = found.test(read(rest)) ? read(rest) : rest
  const at = text.search(found)
  const start = at > LEAD ? text.lastIndexOf(" ", at - LEAD / 2) + 1 || at : 0
  const shown = (start ? "…" : "") + text.slice(start)
  return shown
    .split(new RegExp(found.source, "giu"))
    .map((part, i) => ({ text: part, hit: i % 2 === 1 }))
    .filter((part) => part.text)
}
