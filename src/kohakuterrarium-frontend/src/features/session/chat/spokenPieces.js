/**
 * Cuts an answer that is still being written into pieces that can be read aloud: whole
 * paragraphs, of a long one whole sentences, never the inside of a code block. Pure.
 */

const FENCE = /^\s*(```|~~~)/
/** The end of a sentence; the marks of Chinese and Japanese need no space after them. */
const SENTENCE = /(?<!(?:^|\n)\s*\d{1,3})[.!?…](?=\s)|[。！？]/g
/** A paragraph longer than this is not waited for to its end. */
const LONG = 240

/**
 * Up to where `text` will not change any more, from `from` on; of what is longer than `long`
 * also its whole sentences.
 */
export function settledTo(text, from = 0, long = LONG) {
  let fenced = false
  let at = from
  let settled = from
  for (const line of text.slice(from).split(/(?<=\n)/)) {
    if (FENCE.test(line)) fenced = !fenced
    at += line.length
    if (!fenced && line.trim() === "" && line.endsWith("\n")) settled = at
  }
  const rest = text.slice(settled)
  if (fenced || rest.length < long || rest.includes("|")) return settled
  const ends = [...rest.matchAll(SENTENCE)]
  return ends.length ? settled + ends.at(-1).index + 1 : settled
}

/** Follows one answer: `next(text, whole)` gives what is new and settled in it, all of the rest when it is `whole`. */
export function spokenPieces(long = LONG) {
  let told = ""
  return {
    next(text, whole = false) {
      if (!text.startsWith(told)) told = ""
      const end = whole ? text.length : settledTo(text, told.length, long)
      const piece = text.slice(told.length, end)
      told = text.slice(0, end)
      return piece.trim()
    },
  }
}
