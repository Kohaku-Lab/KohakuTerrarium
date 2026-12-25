/** What is another in the words of a part than before: whole sentences, and of a list its entries. */

import { listText } from "@/platform/i18n/listText"

/** The sentences of a part. The start of a prompt is left out: its file shows what changed. */
function sentences(part) {
  if (!part) return []
  const lead = part.lead && !part.leadFromFile ? [{ label: "", text: part.lead }] : []
  const lines = part.lines.filter((one) => !one.fromFile)
  const from = part.from ? [{ label: "", text: part.from }] : []
  return [...lead, ...lines, ...from].map(({ label = "", text = "", items, whole }) => ({
    label: label || "",
    text: whole ?? text ?? "",
    items,
  }))
}

const same = (a, b) => a.label === b.label && a.text === b.text
const without = (some, others) => some.filter((one) => !others.some((other) => same(one, other)))

/** `text` in three pieces, the middle one being what `other` does not have; cut between words. */
export function pieces(text, other) {
  const [mine, its] = [text, other].map(
    (one) => one.match(/\p{Script=Han}|[^\s\p{Script=Han}]+|\s+/gu) || [],
  )
  const most = Math.min(mine.length, its.length)
  let start = 0
  while (start < most && mine[start] === its[start]) start++
  let end = 0
  while (end < most - start && mine.at(-1 - end) === its.at(-1 - end)) end++
  return [
    mine.slice(0, start).join(""),
    mine.slice(start, mine.length - end).join(""),
    mine.slice(mine.length - end).join(""),
  ]
}

/**
 * The rows that tell the change from the part `before` to `now`: `{ kind, label, pieces }`,
 * `kind` "removed" or "added", what is gone directly before what is there instead.
 */
export function comparedWords(before, now) {
  const [old, fresh] = [sentences(before), sentences(now)]
  const [gone, come] = [without(old, fresh), without(fresh, old)]
  const rows = []
  const add = (kind, one, other) => {
    const text = one.items
      ? listText(one.items.filter((item) => !other?.items?.includes(item)))
      : one.text
    const parts = one.items || !other ? ["", text, ""] : pieces(text, other.text)
    if (text || !other) rows.push({ kind, label: one.label, pieces: parts })
  }
  for (const one of gone) {
    const at = come.findIndex((other) => other.label === one.label && !!other.items === !!one.items)
    const other = at < 0 ? null : come.splice(at, 1)[0]
    add("removed", one, other)
    if (other) add("added", other, one)
  }
  for (const one of come) add("added", one, null)
  return rows
}
