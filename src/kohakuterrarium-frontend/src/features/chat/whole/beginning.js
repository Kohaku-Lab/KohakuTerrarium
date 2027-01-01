/** The beginning of a text that a row of the conversation has room for. */

const LINES = 8
const CHARS = 600

/** `{text, cut}`: `text` up to `lines` lines and `chars` characters. */
export function beginningOf(text, { lines = LINES, chars = CHARS } = {}) {
  let end = Math.min(text.length, chars)
  let at = -1
  for (let line = 0; line < lines; line++) {
    at = text.indexOf("\n", at + 1)
    if (at < 0 || at >= end) break
    if (line === lines - 1) end = at
  }
  const rest = text.slice(end, end + 200)
  if (!rest.trim() && end + rest.length >= text.length) return { text, cut: false }
  return { text: `${text.slice(0, end).trimEnd()}…`, cut: true }
}
