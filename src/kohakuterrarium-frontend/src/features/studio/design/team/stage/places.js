/** Where the members of a team stand: in columns, whoever hears a channel first, then whom they hand on to. */

const COLUMNS = 4

/** `[[name]]`, a list for each column. `facts` is what `raiseAPI.team` gives. */
export function columnsOf(names, { channels = [], wires = [] } = {}) {
  const talks = new Set(channels.flatMap((one) => [...one.listens, ...one.sends]))
  const handed = new Set(wires.filter((one) => one.from !== one.to).map((one) => one.to))
  let row = names.filter((one) => talks.has(one))
  if (!row.length) row = names.filter((one) => !handed.has(one))
  if (!row.length) row = names.slice(0, 1)
  const placed = new Set(row)
  const columns = [row]
  while (columns.length < COLUMNS) {
    const next = names.filter(
      (one) => !placed.has(one) && wires.some(({ from, to }) => to === one && row.includes(from)),
    )
    if (!next.length) break
    next.forEach((one) => placed.add(one))
    columns.push(next)
    row = next
  }
  const rest = names.filter((one) => !placed.has(one))
  if (rest.length) columns.at(-1).push(...rest)
  return columns
}

/**
 * The lines of the stage as `{ id, from, to, on }` between the ids of its boxes: "you",
 * `#channel` and the names of members. `busy` are the members at work.
 */
export function waysOf(names, { channels = [], wires = [] } = {}, busy = new Set()) {
  const known = new Set(names)
  const lines = channels.length
    ? channels.map((one) => ({ from: "you", to: `#${one.name}` }))
    : names.slice(0, 1).map((one) => ({ from: "you", to: one, on: busy.has(one) }))
  for (const { name, listens, sends } of channels)
    for (const one of new Set([...listens, ...sends]))
      if (known.has(one))
        lines.push(
          listens.includes(one)
            ? { from: `#${name}`, to: one, on: busy.has(one) }
            : { from: one, to: `#${name}`, on: busy.has(one) },
        )
  for (const { from, to } of wires)
    if (known.has(from) && known.has(to) && from !== to) lines.push({ from, to, on: busy.has(to) })
  return lines.map((one) => ({ on: false, ...one, id: `${one.from}>${one.to}` }))
}
