/** Two changes of one text, made apart, as one text. Pure functions. */

// Above this many pairs of lines, what lies between equal ends counts as one change.
const MAX_PAIRS = 4_000_000

/** Where `after` differs from `before`: `[{ from, to, lines }]`, each `lines` for `before[from, to)`. */
function changesOf(before, after) {
  let head = 0
  while (head < before.length && head < after.length && before[head] === after[head]) head += 1
  let oldEnd = before.length
  let newEnd = after.length
  while (oldEnd > head && newEnd > head && before[oldEnd - 1] === after[newEnd - 1]) {
    oldEnd -= 1
    newEnd -= 1
  }
  const rows = oldEnd - head
  const columns = newEnd - head
  if (!rows && !columns) return []
  if (!rows || !columns || rows * columns > MAX_PAIRS)
    return [{ from: head, to: oldEnd, lines: after.slice(head, newEnd) }]

  // common[i, j]: how many lines the rests from old line i and new line j share.
  const width = columns + 1
  const common = new Uint32Array((rows + 1) * width)
  for (let i = rows - 1; i >= 0; i--)
    for (let j = columns - 1; j >= 0; j--)
      common[i * width + j] =
        before[head + i] === after[head + j]
          ? common[(i + 1) * width + j + 1] + 1
          : Math.max(common[(i + 1) * width + j], common[i * width + j + 1])

  const changes = []
  let open = null
  let i = 0
  let j = 0
  while (i < rows || j < columns) {
    if (i < rows && j < columns && before[head + i] === after[head + j]) {
      open = null
      i += 1
      j += 1
      continue
    }
    if (!open) changes.push((open = { from: head + i, to: head + i, lines: [] }))
    const gone =
      j === columns || (i < rows && common[(i + 1) * width + j] >= common[i * width + j + 1])
    if (gone) open.to = head + ++i
    else open.lines.push(after[head + j++])
  }
  return changes
}

const isSame = (a, b) =>
  a.from === b.from && a.to === b.to && a.lines.join("\n") === b.lines.join("\n")

function touch(a, b) {
  if (a.from === b.from && (a.to === a.from || b.to === b.from)) return a.to === b.to
  return a.from < b.to && b.from < a.to
}

/**
 * `base` with what `mine` and what `theirs` changed in it, or null where both
 * changed the same lines, or added different ones at the same place.
 */
export function mergeLines(base, mine, theirs) {
  const lines = base.split("\n")
  const own = changesOf(lines, mine.split("\n"))
  const other = changesOf(lines, theirs.split("\n")).filter(
    (change) => !own.some((one) => isSame(one, change)),
  )
  if (own.some((one) => other.some((change) => touch(one, change)))) return null
  const merged = []
  let at = 0
  for (const { from, to, lines: put } of [...own, ...other].sort(
    (a, b) => a.from - b.from || a.to - b.to,
  )) {
    merged.push(...lines.slice(at, from), ...put)
    at = to
  }
  return [...merged, ...lines.slice(at)].join("\n")
}
