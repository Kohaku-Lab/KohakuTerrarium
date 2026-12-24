/** What a card shows of the text of its pearl. Pure. */

import { plainLine } from "@/features/chat/message/plainText"

const escaped = (word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")

/**
 * `excerpt` as `[{text, hit}]`, with each `hit` one of the words that the search found only
 * in the text. The server has it begin where they are.
 */
export function shownText({ kind, excerpt, in_text: words = [] }) {
  const plain = kind === "doc" ? plainLine(excerpt) : excerpt
  if (!words.length) return [{ text: plain, hit: false }]
  const found = new RegExp(`(${words.map(escaped).join("|")})`, "giu")
  // A word can stand in what plain text leaves out, as in the address of a link.
  const text = plain.search(found) < 0 ? excerpt : plain
  return text
    .split(found)
    .map((part, i) => ({ text: part, hit: i % 2 === 1 }))
    .filter((part) => part.text)
}
