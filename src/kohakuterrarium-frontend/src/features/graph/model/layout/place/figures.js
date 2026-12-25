/**
 * Room for the figures of creatures in a finished layout: its rows part where
 * none would fit above a card. All below such a place goes down as one, so the
 * drawing stays the same but for its height. Pure.
 */

import { GROUP_PAD, groupBackdrops } from "@/features/graph/model/layout/place/elk"
import { directionOf, withHeadroom } from "@/features/graph/model/layout/route/ports"
import { fitViewport } from "@/features/graph/model/views/fit"
import { FULL_ZOOM, STANDING, boxesAt, edgeAbove } from "@/features/looks/graph/standing"

/** The height a figure takes over its card. */
const ROOM = STANDING.size * STANDING.tall

/** The creatures of a view's nodes whose card may carry a figure. */
export const creaturesOf = ({ nodes }) => nodes.filter((n) => n.creature).map((n) => n.id)

const inside = (box, frame) =>
  frame.x <= box.x &&
  box.x + box.width <= frame.x + frame.width &&
  frame.y <= box.y &&
  box.y + box.height <= frame.y + frame.height

/** How much lower a figure on the upper edge of `card` has to stand to clear `others`, at the better end. */
function lackOver(card, others) {
  const lacks = ["left", "right"].map((side) => {
    const [her] = boxesAt(side, card, STANDING)
    const over = others.filter(
      (b) => b.y < card.y && b.x < her.x + her.width && her.x < b.x + b.width,
    )
    return Math.max(0, ...over.map((b) => b.y + b.height - her.y))
  })
  return Math.min(...lacks)
}

/**
 * `laid` ({boxes, routes, labels, chosen}) with its rows apart for the figures of
 * the creatures `ids`; `above` is the room they need over the drawing, `rowGap` the
 * least distance between two rows. Null when all of it would then be too small in
 * `canvas` ({width, height}, null while it is not known) for figures of their usual size.
 */
function parted(laid, projection, ids, canvas) {
  const direction = directionOf(laid.chosen)
  const groups = projection.ports ? withHeadroom(projection.groups, direction) : projection.groups
  const cuts = []
  const lowered = (y) => cuts.reduce((at, cut) => (at >= cut.y ? at + cut.by : at), y)
  const boxesNow = () =>
    new Map([...laid.boxes].map(([id, box]) => [id, { ...box, y: lowered(box.y) }]))
  let boxes = boxesNow()
  let top = Infinity
  const rows = ids.filter((id) => boxes.has(id))
  for (const id of rows.sort((a, b) => laid.boxes.get(a).y - laid.boxes.get(b).y)) {
    const frames = groupBackdrops(groups, boxes)
    const card = boxes.get(id)
    const lift = edgeAbove(card, frames)
    const own = lift ? frames.find((frame) => inside(card, frame)) : null
    const edge = { ...card, y: card.y - lift }
    const heads = frames.map((frame) => ({ ...frame, height: GROUP_PAD.top }))
    const others = [...[...boxes].filter(([other]) => other !== id).map(([, b]) => b), ...heads]
    const by = lackOver(edge, others)
    if (by > 0) {
      // A group goes down as a whole, with what lies beside this card in its first row.
      const first = own ? [...boxes.values()].filter((box) => inside(box, own)) : [card]
      cuts.push({ y: Math.min(...first.map((box) => box.y)), by })
      boxes = boxesNow()
    }
    top = Math.min(top, edge.y + by - ROOM)
  }
  const all = [...boxes.values(), ...groupBackdrops(groups, boxes)]
  const start = (key) => Math.min(...all.map((box) => box[key]))
  const [x, y] = [start("x"), start("y")]
  const above = Math.max(0, y - top)
  const width = Math.max(...all.map((box) => box.x + box.width)) - x
  const height = Math.max(...all.map((box) => box.y + box.height)) - y + above
  const bounds = { x, y: y - above, width, height }
  if (canvas && fitViewport(bounds, canvas, null, 0).zoom < FULL_ZOOM) return null
  const at = (point) => ({ ...point, y: lowered(point.y) })
  const moved = (map, change) => new Map([...(map || [])].map(([id, it]) => [id, change(it)]))
  const routes = moved(laid.routes, (points) => points.map(at))
  return { ...laid, boxes, routes, labels: moved(laid.labels, at), above, rowGap: ROOM }
}

/** `laid` with room for the figures of the creatures `ids`, or as it is where that would make it too small in `canvas`. */
export function withFigures(laid, projection, ids, canvas) {
  if (!ids.length) return laid
  const made = parted(laid, projection, ids, canvas) || laid
  const rivals = laid.rivals?.map((r) => parted(r, projection, ids, canvas) || r)
  return { ...made, ...(rivals ? { rivals } : {}) }
}
