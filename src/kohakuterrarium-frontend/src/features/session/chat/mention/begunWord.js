/** The word being typed after an `@` in a composer, and putting what was picked in its place. */

/** The `@word` begun before `caret` in `text` as `{ start, word }`, or null. */
export function begunMention(text, caret) {
  const match = /(^|[^A-Za-z0-9._])@([^\s@]*)$/.exec(text.slice(0, caret))
  if (!match) return null
  return { start: caret - match[2].length - 1, word: match[2].toLowerCase() }
}

/** `text` with `picked` and a space from `start` to `end`, and where the caret goes. */
export function withPicked(text, start, end, picked) {
  const before = text.slice(0, start)
  const head = `${before}${/[A-Za-z0-9._]$/.test(before) ? " " : ""}${picked} `
  return { text: head + text.slice(end).replace(/^ /, ""), caret: head.length }
}
