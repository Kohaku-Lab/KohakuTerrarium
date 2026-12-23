/**
 * One session's graph for a narrow screen: creatures are columns, and every
 * channel, direct reach and output wire is a row across them. Pure.
 *
 * A row is `{ id, kind, dim, cells, from, to }` with `kind` "channel", "direct"
 * or "wire" and `from`/`to` its first and last column. A channel's cells are
 * `{ col, send, listen }` and the row has its `channel`; the others have the
 * `source` column and cells `{ col, dim }` for the creatures they lead to.
 */

import { projectGraph } from "@/features/graph/model/data/projection"

const LINKS = ["direct", "wire"]

const span = (cols) => ({ from: Math.min(...cols), to: Math.max(...cols) })

/**
 * `{ columns: [{ id, creature, dim }], rows }`. With `focusId` what it is not
 * linked to is `dim`; `order` names the creatures as they stand elsewhere on
 * the screen, and those it leaves out come last.
 */
export function phoneGraph(model, sessionId, { focusId = null, order = [] } = {}) {
  const projection = projectGraph(model, { sessionId, groupBy: "none", focusId })
  const { nodes, edges, dimmed } = projection
  const placeOf = ({ creature }) => {
    const i = order.indexOf(creature.name)
    return i < 0 ? order.length : i
  }
  const columns = nodes
    .filter((node) => node.kind === "creature")
    .map((node) => ({ id: node.id, creature: node.creature, dim: dimmed.has(node.id) }))
    .sort((a, b) => placeOf(a) - placeOf(b))
  const colOf = new Map(columns.map((column, i) => [column.id, i]))
  const linked = edges.filter((edge) => colOf.has(edge.source))

  const channelRows = nodes
    .filter((node) => node.kind === "channel")
    .map(({ id, channel }) => {
      const cells = linked
        .filter((edge) => edge.kind === "channel" && edge.target === id)
        .map(({ source, mode }) => ({
          col: colOf.get(source),
          send: mode !== "listen",
          listen: mode !== "send",
        }))
        .sort((a, b) => a.col - b.col)
      return {
        id,
        kind: "channel",
        channel,
        cells,
        dim: dimmed.has(id),
        ...(cells.length ? span(cells.map((cell) => cell.col)) : { from: null, to: null }),
      }
    })

  const linkRows = LINKS.flatMap((kind) =>
    columns.flatMap(({ id }, source) => {
      const cells = linked
        .filter((edge) => edge.kind === kind && edge.source === id && colOf.has(edge.target))
        .map((edge) => ({ col: colOf.get(edge.target), dim: dimmed.has(edge.id) }))
        .sort((a, b) => a.col - b.col)
      if (!cells.length) return []
      const dim = cells.every((cell) => cell.dim)
      return [
        {
          id: `${kind}:${id}`,
          kind,
          source,
          cells,
          dim,
          ...span([source, ...cells.map((cell) => cell.col)]),
        },
      ]
    }),
  )
  return { columns, rows: [...channelRows, ...linkRows] }
}

/** For each column the index of the last row that reaches it, or -1. */
export function lastRows({ columns, rows }) {
  return columns.map((_, col) =>
    rows.reduce(
      (last, row, i) => (row.source === col || row.cells.some((c) => c.col === col) ? i : last),
      -1,
    ),
  )
}
