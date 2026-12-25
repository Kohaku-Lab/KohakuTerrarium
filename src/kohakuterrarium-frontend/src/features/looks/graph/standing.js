/**
 * Where a figure stands on or in its card in the graph. Boxes are
 * `{x, y, width, height}` in units of the graph.
 */

/** Room between the end of a card and its figure. */
export const INDENT = 10
const SIZE = 80
// No figure is smaller than this on the screen, in px.
const LEAST = 64

/** The figure of the usual size with the tallest and the widest loops there are. */
export const STANDING = Object.freeze({ size: SIZE, tall: 1.35, wide: 1.6 })

/** The least zoom of the graph at which a figure has that size. */
export const FULL_ZOOM = LEAST / SIZE

/** The size of a figure at a zoom of the graph, and the least it may shrink to. */
export const sizeAt = (zoom) => Math.max(SIZE, LEAST / zoom)
export const leastAt = (zoom) => LEAST / zoom

// The size of a figure on the composer of an opened node, on the screen in px.
const IN_NODE = 120

/** The size of the figure in an opened node of `box`, 0 where it would leave the words too little room. */
export function sizeInNode(box, zoom) {
  const size = Math.max(IN_NODE, IN_NODE / zoom)
  return box && box.width >= size * 3 && box.height >= size * 3.5 ? size : 0
}

// What the end of a line takes: its head and the first stretch behind it.
const END = 24
const RIM = 8

function endBox(at, to) {
  const far = Math.hypot(to.x - at.x, to.y - at.y) || 1
  const reach = Math.min(1, END / far)
  const tip = { x: at.x + (to.x - at.x) * reach, y: at.y + (to.y - at.y) * reach }
  return {
    x: Math.min(at.x, tip.x) - RIM,
    y: Math.min(at.y, tip.y) - RIM,
    width: Math.abs(tip.x - at.x) + 2 * RIM,
    height: Math.abs(tip.y - at.y) + 2 * RIM,
  }
}

/** Both ends of a line of the graph (`data` of its element), as boxes. */
export function lineEnds({ ports, points, line, direction }) {
  if (ports && line !== "orthogonal") {
    const [a, b] = ports
    if (line === "straight") return [endBox(a, b), endBox(b, a)]
    const [dx, dy] = direction === "down" ? [0, END] : [END, 0]
    return [endBox(a, { x: a.x + dx, y: a.y + dy }), endBox(b, { x: b.x - dx, y: b.y - dy })]
  }
  if (!(points?.length > 1)) return []
  return [endBox(points[0], points[1]), endBox(points.at(-1), points.at(-2))]
}

const meet = (a, b) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height

/**
 * What a figure of `size` takes that stands with its left edge at `x` and its feet
 * at `foot`: `tall` and `wide` in sizes, `beside` the width of its helpers on the
 * side of `side`.
 */
function boxesOf(side, x, foot, { size, tall = 1, wide = 1, beside = 0, low = 0 }) {
  const past = (size * (wide - 1)) / 2
  const boxes = [
    { x: x - past, y: foot - size * tall, width: size + 2 * past, height: size * tall },
  ]
  if (beside)
    boxes.push({
      x: side === "left" ? x + size : x - beside,
      y: foot - low,
      width: beside,
      height: low,
    })
  return boxes
}

/** What a figure takes on the upper edge of `card` at one end, `out` past its usual place. */
export function boxesAt(side, card, figure, out = 0) {
  const x =
    side === "left" ? card.x + INDENT - out : card.x + card.width - INDENT - figure.size + out
  return boxesOf(side, x, card.y, figure)
}

/** Whether one of `cards` lies under a figure that stands on or in (`at.inside`) its `card` at `at`. */
export function isUnder(cards, card, at) {
  const foot = at.inside ? { ...card, y: card.y + card.height } : card
  const boxes = boxesAt(at.side, foot, at, at.out)
  return cards.some((other) => boxes.some((box) => meet(box, other)))
}

// How much of a figure may reach past the end of its card.
const PAST = 0.25

/**
 * Where a figure on the upper edge of `card` covers nothing in `taken`, as `{side, out}`,
 * the end she stands at (`now`) first; null for nowhere. She stands further `out` only
 * when both ends are taken.
 */
export function freePlace(card, figure, taken, now = "") {
  const sides = [...new Set([now || "left", "left", "right"])]
  const most = INDENT + figure.size * PAST
  // How far out she has to go to clear all she meets there.
  const lacks = (side, out) =>
    Math.max(
      0,
      ...boxesAt(side, card, figure, out).flatMap((box) =>
        taken
          .filter((other) => meet(box, other))
          .map((other) =>
            side === "left" ? box.x + box.width - other.x : other.x + other.width - box.x,
          ),
      ),
    )
  const near = sides.find((side) => !lacks(side, 0))
  if (near) return { side: near, out: 0 }
  for (const side of sides) {
    const out = Math.ceil(lacks(side, 0))
    if (out <= most && !lacks(side, out)) return { side, out }
  }
  return null
}

// How far below the upper edge of its group a card of the first row lies, at most.
export const FIRST_ROW = 72

/** How far above `card` the upper edge of its group lies when only the head of the group is between them, else 0. */
export function edgeAbove(card, groups) {
  const own = groups.find(
    (g) =>
      g.x <= card.x &&
      g.x + g.width >= card.x + card.width &&
      g.y < card.y &&
      g.y + g.height >= card.y + card.height,
  )
  const lift = own ? card.y - own.y : 0
  return lift <= FIRST_ROW ? lift : 0
}

// Between the words of a card and the figure in it.
const GAP = 4
const STEP = 2

/**
 * Where a figure stands in its own `card`, feet on the lower edge, as near to the right
 * end as `held` lets her: `{side, out, size, helpers}`, the largest size from `least` up;
 * null for nowhere. She keeps right of `words` and reaches past the upper edge by half of
 * the way to the nearest of `others`. Her helpers come along (`helpers`) where they cover
 * nothing of the card, `soft` words included, beside her.
 */
export function placeInside(
  card,
  figure,
  least,
  { words = [], soft = [], held = [], others = [] },
) {
  const end = card.x + card.width
  const left = Math.max(card.x, ...words.map((word) => word.x + word.width + GAP))
  const above = others
    .filter((o) => o.x < end && o.x + o.width > left && o.y < card.y)
    .map((o) => (card.y + Math.min(card.y, o.y + o.height)) / 2)
  const roof = Math.max(-Infinity, ...above)
  const rights = [end, ...held.map((box) => box.x)].filter((x) => x <= end).sort((a, b) => b - a)
  for (let size = figure.size; size >= least; size -= STEP) {
    if (card.y + card.height - size * (figure.tall || 1) < roof) continue
    for (const right of rights) {
      const x = right - (size * ((figure.wide || 1) + 1)) / 2
      const foot = card.y + card.height
      const [own] = boxesOf("right", x, foot, { ...figure, size, beside: 0 })
      if (own.x < left || held.some((other) => meet(own, other))) continue
      const width = (figure.beside || 0) * (size / figure.size)
      const beside = { x: own.x - width, y: foot - figure.low, width, height: figure.low }
      // What she covers herself fades and is not in the way.
      const near = [...words, ...held, ...soft.filter((word) => word.x + word.width <= own.x)]
      const helpers = width > 0 && beside.x >= card.x && !near.some((other) => meet(beside, other))
      return { side: "right", out: x + size + INDENT - end, size, helpers }
    }
  }
  return null
}
