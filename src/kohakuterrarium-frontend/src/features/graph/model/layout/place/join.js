/**
 * A few newcomers in a finished arrangement: each gets a free place beside
 * its own kind, and everything else stays where it is. Pure.
 */

import { groupBackdrops, sizeOf } from "@/features/graph/model/layout/place/elk"

const GAP = 36
const MARGIN = 20
/** The share of the arranged nodes that may come or go before all are arranged anew. */
const FEW = 0.15

/** Whether `changes` nodes are few enough of `arranged` to leave the arrangement as it is. */
export const isFew = (changes, arranged) => changes <= Math.floor(arranged * FEW)

const meets = (a, b, margin = 0) =>
  a.x < b.x + b.width + margin &&
  b.x < a.x + a.width + margin &&
  a.y < b.y + b.height + margin &&
  b.y < a.y + a.height + margin

const middle = (b) => ({ x: b.x + b.width / 2, y: b.y + b.height / 2 })

/** The area of the rectangle around `boxes`. */
function areaOf(boxes) {
  const span = (from, size) =>
    Math.max(...boxes.map((b) => b[from] + b[size])) - Math.min(...boxes.map((b) => b[from]))
  return span("x", "width") * span("y", "height")
}

/** The places right beside `boxes`: below and above each, `rowGap` away, and at both sides of it. */
const placesBeside = (boxes, { width, height }, rowGap) =>
  boxes.flatMap((b) => [
    { x: b.x, y: b.y + b.height + rowGap, width, height },
    { x: b.x, y: b.y - rowGap - height, width, height },
    { x: b.x + b.width + GAP, y: b.y, width, height },
    { x: b.x - GAP - width, y: b.y, width, height },
  ])

/**
 * The boxes of all nodes of `projection` when those not in `boxes` join, or
 * null where one of them has no free place beside its own kind.
 */
export function joined({ nodes, edges, groups }, boxes, rowGap = GAP) {
  const all = new Map(nodes.filter((n) => boxes.has(n.id)).map((n) => [n.id, boxes.get(n.id)]))
  for (const node of nodes) {
    if (all.has(node.id)) continue
    const kin = nodes.filter(
      (n) => all.has(n.id) && n.kind === node.kind && n.parent === node.parent,
    )
    const frames = groupBackdrops(groups, all).filter((f) => f.group.id !== node.parent)
    const others = nodes.filter((n) => all.has(n.id) && n.parent !== node.parent)
    const ends = edges.flatMap((e) =>
      e.source === node.id ? [e.target] : e.target === node.id ? [e.source] : [],
    )
    const near = ends.filter((id) => all.has(id)).map((id) => middle(all.get(id)))
    const costOf = (at, frame) => {
      const { x, y } = middle(at)
      const lines = near.reduce((sum, p) => sum + Math.abs(p.x - x) + Math.abs(p.y - y), 0)
      // A place within the drawing goes before one that makes it larger, and that before short lines.
      const grown = areaOf([...all.values(), at]) + (frame ? frame.width * frame.height : 0)
      return grown / 100 + lines / Math.max(1, near.length)
    }
    let best = null
    for (const at of placesBeside(
      kin.map((n) => all.get(n.id)),
      sizeOf(node),
      rowGap,
    )) {
      const grown = groupBackdrops(groups, new Map([...all, [node.id, at]]))
      const frame = grown.find((f) => f.group.id === node.parent)
      const around = frame || at
      const free =
        !kin.some((n) => meets(at, all.get(n.id), MARGIN)) &&
        !others.some((n) => meets(around, all.get(n.id), MARGIN)) &&
        !frames.some((f) => meets(around, f, MARGIN))
      if (!free) continue
      const cost = costOf(at, frame)
      if (!best || cost < best.cost) best = { at, cost }
    }
    if (!best) return null
    all.set(node.id, best.at)
  }
  return all
}
