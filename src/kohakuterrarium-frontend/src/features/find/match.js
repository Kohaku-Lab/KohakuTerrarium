/**
 * How well an entry answers what was typed. Pure functions.
 *
 * An entry is `{ id, label, also?, description?, words? }`: `also` is a second name of it, which
 * counts as much as the label, and `words` is what else leads there; neither is shown. Every
 * word that was typed has to be in one of them, and the worst one counts.
 */

/** The score of an entry that has only the letters, in their order. */
export const LOOSE = 1
const NONE = 0
const PLAIN = /^[\x20-\x7e]+$/

const asText = (value) => String(value || "").toLowerCase()

/** Whether a word of `text` begins with `word`; scripts without spaces have it anywhere. */
function begins(text, word) {
  if (!PLAIN.test(word)) return text.includes(word)
  for (let at = text.indexOf(word); at >= 0; at = text.indexOf(word, at + 1))
    if (at === 0 || !/[a-z0-9]/.test(text[at - 1])) return true
  return false
}

/** Whether the letters of `word` come in this order. */
function loosely(text, word) {
  let at = 0
  for (const letter of word) {
    at = text.indexOf(letter, at) + 1
    if (!at) return false
  }
  return true
}

function scoreWord({ label, also, words, description }, word) {
  if (label === word || also === word) return 100
  if (label.startsWith(word)) return 90
  if (begins(label, word)) return 80
  if (begins(words, word)) return 50
  if (word.length > 1 && label.includes(word)) return 40
  if (begins(description, word)) return 20
  return word.length > 2 && loosely(label, word) ? LOOSE : NONE
}

/** 0 for an entry that does not answer `text`. */
export function score(entry, text) {
  const own = {
    label: asText(entry.label),
    also: asText(entry.also),
    words: asText(entry.words),
    description: asText(entry.description),
  }
  const typed = asText(text).split(/\s+/).filter(Boolean)
  return Math.min(...typed.map((word) => scoreWord(own, word)))
}

/**
 * The groups `[{ id, entries }]` with what answers `text`, the best first in each and the
 * group with the best one first. What only matches loosely is left out when anything else is there.
 */
export function answers(groups, text) {
  const scored = groups.map((group) => ({
    ...group,
    entries: group.entries
      .map((entry) => ({ entry, points: score(entry, text) }))
      .filter(({ points }) => points > NONE)
      .sort((a, b) => b.points - a.points),
  }))
  const best = Math.max(NONE, ...scored.flatMap(({ entries }) => entries.map((e) => e.points)))
  const least = best > LOOSE ? LOOSE + 1 : LOOSE
  return scored
    .map((group) => ({ ...group, entries: group.entries.filter((e) => e.points >= least) }))
    .filter(({ entries }) => entries.length)
    .sort((a, b) => b.entries[0].points - a.entries[0].points)
    .map((group) => ({ ...group, entries: group.entries.map(({ entry }) => entry) }))
}
