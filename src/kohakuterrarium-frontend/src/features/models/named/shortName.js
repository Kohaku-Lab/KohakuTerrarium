/** The name of a model in little room: whole words of it, with "…" for the others. */

const CUT = "…"
const WORD = /[^-_: ]+/g
const NUMBER = /\d/
const DATE = /^\d{6,}$/
/** What a version beside its word tells, in letters. */
const VERSION_WORTH = 8

/** The words of `name` as `{ from, to, worth, version }`; `version` is what a number adds beside the word before it. */
function wordsOf(name) {
  return [...name.matchAll(WORD)].map(({ 0: word, index: from }) => {
    const isDate = DATE.test(word)
    const version = NUMBER.test(word) && !isDate ? VERSION_WORTH : 0
    return { from, to: from + word.length, worth: isDate ? 0 : word.length + 0.5, version }
  })
}

/** What can be left of `count` words: a row of them, or some of the start and of the end, as `[from, to]` pairs. */
function* choices(count) {
  for (let from = 0; from < count; from++) for (let to = count; to > from; to--) yield [[from, to]]
  for (let head = count - 2; head > 0; head--)
    for (let tail = head + 1; tail < count; tail++)
      yield [
        [0, head],
        [tail, count],
      ]
}

/**
 * `name` in at most `room` letters: the words that tell most, those of the start where others
 * tell the same. A version counts beside the word it belongs to. A single long word is cut
 * behind its start.
 */
export function shortName(name, room) {
  if (name.length <= room) return name
  const words = wordsOf(name)
  const start = name.slice(0, Math.max(0, room - CUT.length)).replace(/[-_: .]+$/, "")
  let best = { told: 0, text: start + CUT }
  for (const rows of choices(words.length)) {
    const parts = rows.map(([from, to]) => name.slice(words[from].from, words[to - 1].to))
    const text = [rows[0][0] ? "" : null, ...parts, rows.at(-1)[1] < words.length ? "" : null]
      .filter((part) => part !== null)
      .join(CUT)
    if (text.length > room) continue
    const told = rows
      .flatMap(([from, to]) =>
        words.slice(from, to).map((word, i) => word.worth + (i || !from ? word.version : 0)),
      )
      .reduce((sum, one) => sum + one, 0)
    if (told > best.told) best = { told, text }
  }
  return best.text
}
