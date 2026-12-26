/** The name of a model in little room: the words that tell it from others, with "…" for the rest. */

const CUT = "…"
/** `qwen3.8` is two words, `k3.1` is one. */
const WORD = /[a-z]{3,}(?=\d)|[^-_: ]+/gi
const NUMBER = /\d/
/** What tells no model from another: a date, "latest". */
const IDLE = /^(\d{6,}|latest)$/i
/** The worth of words beside their letters: the version, what follows its first number, the word before it, the maker. */
const VERSION = 20
const VERSION_MORE = 10
const BEFORE_VERSION = 2
const MAKER = 2
/** A piece of a word: less than any whole word but the maker's. */
const PIECE = 2
const PIECE_LETTER = 0.1

/** The words of `name` as `{ from, to, worth }`, and its version as `[first, behind]`: the first words with a number. */
function wordsOf(name) {
  const words = [...name.matchAll(WORD)].map(({ 0: word, index }) => ({
    word,
    from: index,
    to: index + word.length,
  }))
  const numbered = ({ word }) => NUMBER.test(word) && !IDLE.test(word)
  const first = words.findIndex(numbered)
  let behind = first
  while (behind >= 0 && behind < words.length && numbered(words[behind])) behind++
  const worth = ({ word }, i) => {
    if (IDLE.test(word)) return 0
    if (i >= first && i < behind) return i === first ? VERSION : VERSION_MORE
    if (!i) return MAKER
    return word.length + 0.5 + (i === first - 1 ? BEFORE_VERSION : 0)
  }
  return {
    words: words.map((one, i) => ({ ...one, worth: worth(one, i) })),
    version: [first, behind],
  }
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

/** The version with a piece of the word before it or behind it, as `{ told, text }`. */
function* pieces(name, { words, version: [first, behind] }, room) {
  if (first < 0) return
  const version = name.slice(words[first].from, words[behind - 1].to)
  const told = words.slice(first, behind).reduce((sum, one) => sum + one.worth, 0)
  const end = behind < words.length ? CUT : ""
  const letters = room - version.length - CUT.length
  const piece = (at, count) => words[at].word.slice(0, count)
  if (first && letters - end.length > 1) {
    const text = piece(first - 1, letters - end.length)
    const more = first > 1 ? PIECE + BEFORE_VERSION : 0
    yield { told: told + more + text.length * PIECE_LETTER, text: text + CUT + version + end }
  }
  if (!end) return
  const between = name.slice(words[behind - 1].to, words[behind].from)
  for (const [text, more] of [
    [version, 0],
    [name.slice(0, words[behind - 1].to), first ? MAKER : 0],
  ]) {
    const count = room - text.length - between.length - CUT.length
    if (count > 1)
      yield {
        told: told + more + PIECE + count * PIECE_LETTER,
        text: text + between + piece(behind, count) + CUT,
      }
  }
}

/**
 * `name` in at most `room` letters: its version and the words that tell most, the maker at its
 * start last; those of the start where others tell the same. "…" stands for what is left out,
 * at the start only where it has room. Where no word fits beside the version a piece of one does,
 * and a single long word is cut behind its start.
 */
export function shortName(name, room) {
  if (name.length <= room) return name
  const parted = wordsOf(name)
  const { words } = parted
  const start = name.slice(0, Math.max(0, room - CUT.length)).replace(/[-_: .]+$/, "")
  let best = { told: 0, text: start + CUT }
  for (const rows of choices(words.length)) {
    const kept = rows.map(([from, to]) => name.slice(words[from].from, words[to - 1].to))
    const text = kept.join(CUT) + (rows.at(-1)[1] < words.length ? CUT : "")
    if (text.length > room) continue
    const told = rows
      .flatMap(([from, to]) => words.slice(from, to))
      .reduce((sum, one) => sum + one.worth, 0)
    const lead = rows[0][0] && text.length + CUT.length <= room ? CUT : ""
    if (told > best.told) best = { told, text: lead + text }
  }
  for (const one of pieces(name, parted, room)) if (one.told > best.told) best = one
  return best.text
}
