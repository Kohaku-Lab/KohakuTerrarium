/**
 * The lines a tool changed in a file (`resultMeta.change`, see
 * `utils/file/text/change.py`) as a page shows them. Pure functions.
 */

const linesOf = (text) => {
  const lines = String(text ?? "").split("\n")
  if (lines[lines.length - 1] === "") lines.pop()
  return lines
}

/** The numbers of the places that can be taken back one by one. */
export function placesOf(change) {
  if (!change || change.lost) return []
  return change.made ? [0] : (change.hunks || []).map((_, n) => n)
}

export const placeKey = (change, n) => `${change.id}:${n}`

/** Hunks as `UnifiedDiff` draws them, one for each place; of a new file there are none. */
export function changeHunks(change) {
  const places = change?.hunks || []
  let shift = 0
  let shownTo = 0
  return places.map((place, n) => {
    const [old, now] = [linesOf(place.old), linesOf(place.new)]
    const next = places[n + 1]?.at ?? Infinity
    const above = linesOf(place.above)
    const kept = above.filter((_, i) => place.at - above.length + i > shownTo)
    const below = linesOf(place.below).filter((_, i) => place.at + now.length + i < next)
    const from = place.at - kept.length
    let [wasAt, isAt] = [from - shift, from]
    const context = (text) => ({ kind: "context", text, old: wasAt++, new: isAt++ })
    const lines = [
      ...kept.map(context),
      ...old.map((text) => ({ kind: "removed", text, old: wasAt++, new: null })),
      ...now.map((text) => ({ kind: "added", text, old: null, new: isAt++ })),
      ...below.map(context),
    ]
    const hunk = {
      old_start: from - shift,
      old_lines: kept.length + old.length + below.length,
      new_start: from,
      new_lines: kept.length + now.length + below.length,
      header: "",
      lines,
    }
    shift += now.length - old.length
    shownTo = isAt - 1
    return hunk
  })
}

/** `{added, removed}` lines of what is left of one change; `isUndone(change, n)` says which places are taken back. */
export function changeCounts(change, isUndone = () => false) {
  if (change?.made) return { added: isUndone(change, 0) ? 0 : change.made.lines || 0, removed: 0 }
  const left = (change?.hunks || []).filter((_, n) => !isUndone(change, n))
  return left.reduce(
    (sum, place) => ({
      added: sum.added + linesOf(place.new).length,
      removed: sum.removed + linesOf(place.old).length,
    }),
    { added: 0, removed: 0 },
  )
}

function argsOf(call) {
  if (typeof call?.args !== "string") return call?.args || {}
  try {
    return JSON.parse(call.args) || {}
  } catch {
    return {}
  }
}

/** The text of a file that `call` made; its change holds none. */
export const madeText = (call) => {
  const { content } = argsOf(call)
  return typeof content === "string" ? content : null
}

const sameRun = (one, other) => {
  let count = 0
  while (count < one.length && count < other.length && one[count] === other[count]) count += 1
  return count
}

/**
 * Where the new lines of `place` stand in `lines`, as `{from, to}`; for lines that
 * are only gone, `to` is the line before the gap and `from` the one behind it. Null
 * when they do not stand there any more.
 */
export function findChange(lines, place) {
  const [want, above, below] = [linesOf(place.new), linesOf(place.above), linesOf(place.below)]
  let best = null
  for (let at = 0; at + want.length <= lines.length; at++) {
    if (want.some((line, i) => lines[at + i] !== line)) continue
    const end = at + want.length
    const up = sameRun([...above].reverse(), lines.slice(Math.max(0, at - 3), at).reverse())
    const down = sameRun(below, lines.slice(end, end + 3))
    const score = up + down
    const far = Math.abs(at + 1 - place.at)
    if (!want.length && score < Math.min(above.length + below.length, 3)) continue
    if (!best || score > best.score || (score === best.score && far < best.far))
      best = { score, far, from: at + 1, to: end }
  }
  if (!best) return null
  const known = above.length + below.length
  if (want.length < 3 && best.score < Math.min(known, 2)) return null
  return { from: best.from, to: best.to }
}
