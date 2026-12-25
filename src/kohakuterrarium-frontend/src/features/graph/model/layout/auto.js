/**
 * Layout entry point. Each view runs one or more candidate placements and
 * keeps the one with the lowest place-and-route cost (crossings, edges
 * through nodes, overlap, wire length, and area fitted to the viewport's
 * aspect ratio).
 */

import { labelDrawing } from "@/features/graph/model/layout/labels"
import { measureLayout } from "@/features/graph/model/layout/metrics"
import {
  DOCK_SIDES,
  dockBlock,
  slotDocks,
  stripDock,
  withoutDock,
} from "@/features/graph/model/layout/place/dock"
import {
  beyondChannels,
  flowEndpoints,
  layeredPlacement,
  NODE_SIZE,
} from "@/features/graph/model/layout/place/elk"
import { networkPlacement } from "@/features/graph/model/layout/place/network"
import { directionOf, withHeadroom } from "@/features/graph/model/layout/route/ports"
import { stackedTree, treePlacement } from "@/features/graph/model/layout/place/tree"

export const DEFAULT_ASPECT = 16 / 10
const DOCK_ON = 2

const layered =
  (direction, variant = {}) =>
  (p, ctx) =>
    layeredPlacement(p, direction, { ...variant, aspect: ctx.aspect })

/** The team on both sides of its channels; null where that is no other drawing. */
const bothSides = (direction) => async (p, ctx) => {
  const beyond = beyondChannels(p)
  return beyond.size ? layeredPlacement(p, direction, { beyond, aspect: ctx.aspect }) : null
}

const FLOW = { modelOrder: true }
/** Teams from this size on are also laid out with fewer in one layer. */
const MANY = 9

/** A big team in which few hand on work, in several columns about as wide as the viewport; else null. */
const wrapped = (direction, variant) => async (p, ctx) => {
  const count = p.nodes.length
  if (count < MANY || p.edges.length * 2 > count) return null
  const { width, height } = NODE_SIZE.stage
  const [wide, high] = [width + 64, height + 36]
  const rows = Math.sqrt((count * wide) / (high * ctx.aspect))
  const most = Math.max(3, Math.round(direction === "DOWN" ? count / rows : rows))
  return layeredPlacement(p, direction, { ...variant, most, aspect: ctx.aspect })
}

/** Candidate placements per view mode; each runs as (projection, {aspect}), and may have none. */
export const CANDIDATES = Object.freeze({
  network: [
    { name: "layered-right", run: layered("RIGHT") },
    { name: "layered-right-bk", run: layered("RIGHT", { placement: "BRANDES_KOEPF" }) },
    { name: "layered-right-sides", run: bothSides("RIGHT") },
    { name: "layered-down", run: layered("DOWN") },
    { name: "layered-down-bk", run: layered("DOWN", { placement: "BRANDES_KOEPF" }) },
    { name: "layered-down-sides", run: bothSides("DOWN") },
    { name: "network", run: (p, ctx) => networkPlacement(p, ctx) },
  ],
  flow: [
    { name: "flow-right", run: layered("RIGHT", FLOW) },
    { name: "flow-right-bk", run: layered("RIGHT", { ...FLOW, placement: "BRANDES_KOEPF" }) },
    { name: "flow-right-wrap", run: wrapped("RIGHT", FLOW) },
    { name: "flow-down", run: layered("DOWN", FLOW) },
    { name: "flow-down-bk", run: layered("DOWN", { ...FLOW, placement: "BRANDES_KOEPF" }) },
  ],
  tiers: [
    { name: "tree-stack-2", run: async (p) => stackedTree(p, { cols: 2 }) },
    { name: "tree-stack-1", run: async (p) => stackedTree(p, { cols: 1 }) },
    { name: "tree", run: (p, ctx) => treePlacement(p, { ...ctx, algorithm: "mrtree" }) },
    { name: "tree-layered", run: (p, ctx) => treePlacement(p, { ...ctx, algorithm: "layered" }) },
  ],
})

function routeList(projection, routes) {
  const out = []
  for (const e of projection.edges) {
    const points = routes.get(e.id)
    if (!points || e.layoutOnly) continue
    const [source, target] = flowEndpoints(e)
    out.push({ id: e.id, source, target, points })
  }
  return out
}

/**
 * Lay out `projection` for `mode` against a viewport of `aspect`
 * (width / height). When `projection.dock` names a group ({groupId,
 * memberIds}), the best plain candidates are also re-docked: the group
 * moved on that very layout, and laid out without it, each docked on every
 * side and in the best free slots; all variants compete on the same cost.
 * `side` edges are led after the placement and take no part here.
 * Resolves to
 * {boxes, routes, labels, chosen, metrics, tried: [{name, metrics}], rivals},
 * `rivals` being the best of each way a drawing can run, the chosen one included.
 */
export async function layoutGraph(input, mode = "network", { aspect = DEFAULT_ASPECT } = {}) {
  const projection = input.edges.some((e) => e.side)
    ? { ...input, edges: input.edges.filter((e) => !e.side) }
    : input
  const candidates = CANDIDATES[mode] || CANDIDATES.network
  const ctx = { aspect: aspect > 0 ? aspect : DEFAULT_ASPECT }
  const tried = []
  let best = null
  const rivals = new Map()
  // Between ports the lines of a drawing that runs down pass below the heads of the groups.
  const roomFor = (p, name) =>
    p.ports ? { ...p, groups: withHeadroom(p.groups, directionOf(name)) } : p
  const consider = (name, placed) => {
    // Every candidate is labelled the same way, so how cleanly it labels is part of its cost.
    const { labels, hits } = labelDrawing(roomFor(projection, name), placed)
    const metrics = measureLayout(placed.boxes, routeList(projection, placed.routes), {
      ...ctx,
      labelHits: hits,
    })
    tried.push({ name, metrics })
    const entry = { ...placed, labels, chosen: name, metrics }
    if (!best || metrics.cost < best.metrics.cost) best = entry
    const way = name.split(/[~+]/)[0].replace(/-(bk|sides|wrap)$/, "")
    if (!rivals.has(way) || metrics.cost < rivals.get(way).metrics.cost) rivals.set(way, entry)
  }
  const attempt = async (name, run) => {
    try {
      return await run()
    } catch (err) {
      tried.push({ name, error: err?.message || String(err) })
      return null
    }
  }
  // A projection with a `dock` group is also laid out without it, the group then docked on each side.
  const docked = projection.dock?.memberIds?.length ? withoutDock(projection) : null
  const dockOnto = (name, base) => {
    const whole = roomFor(projection, name)
    for (const side of DOCK_SIDES) consider(`${name}-${side}`, dockBlock(base, whole, side))
    for (const slot of slotDocks(base, whole, ctx.aspect))
      consider(`${name}-${slot.name}`, slot.placed)
  }
  const plain = []
  for (const candidate of candidates) {
    const placed = await attempt(candidate.name, () =>
      candidate.run(roomFor(projection, candidate.name), ctx),
    )
    if (!placed) continue
    consider(candidate.name, placed)
    plain.push({ candidate, placed, cost: tried[tried.length - 1].metrics.cost })
  }
  // Docking is tried on the best plain layouts only; the rest rarely win and cost a full layout each.
  if (docked)
    for (const { candidate, placed } of plain.sort((a, b) => a.cost - b.cost).slice(0, DOCK_ON)) {
      // Re-placing the group on this very layout can only move the group, never disturb the rest.
      dockOnto(`${candidate.name}~dock`, stripDock(placed, projection))
      const base = await attempt(`${candidate.name}+dock`, () =>
        candidate.run(roomFor(docked, candidate.name), ctx),
      )
      if (base) dockOnto(`${candidate.name}+dock`, base)
    }
  if (!best)
    throw new Error(
      tried.map((t) => `${t.name}: ${t.error}`).join("; ") || "no layout candidate succeeded",
    )
  return { ...best, tried, rivals: [...rivals.values()] }
}
