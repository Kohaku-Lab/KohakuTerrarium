/** What somebody said in pieces, as one text; and whether it was the device that spoke. Pure. */

import { withSpoken } from "@/features/voice/hearing/withSpoken"

/** `pieces` in one line. A model ends each with a full stop, also where the speaker only paused. */
export function joinPieces(pieces) {
  return pieces.reduce((text, piece) => {
    if (!text) return piece
    const open = text.replace(/。$/, "，")
    return withSpoken(open, piece, [open.length, open.length]).text
  }, "")
}

/** What goes on has no full stop yet. */
export const openEnded = (text) => text.replace(/[。.]$/, "")

const letters = (text) => text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "")
const pairs = (text) => Array.from({ length: text.length - 1 }, (_, i) => text.slice(i, i + 2))
/** A word or two can be an answer although it was also read. */
const FEW = 6
const ALIKE = 0.8

/** Whether `heard` is what was `read` aloud meanwhile, come back through the microphone. */
export function isEcho(heard, read, { strict = false } = {}) {
  const words = letters(heard)
  const all = letters(read)
  if (!words || !all) return false
  if (words.length < FEW) return strict && all.includes(words)
  const there = new Set(pairs(all))
  const found = pairs(words)
  return found.filter((one) => there.has(one)).length / found.length >= ALIKE
}
