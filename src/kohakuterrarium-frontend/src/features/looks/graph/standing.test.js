import { expect, it } from "vitest"

import {
  INDENT,
  edgeAbove,
  freePlace,
  isUnder,
  lineEnds,
  placeInside,
  sizeAt,
  sizeInNode,
} from "@/features/looks/graph/standing"

const card = { x: 0, y: 200, width: 208, height: 75 }
const words = (x, width, y = 150) => ({ x, y, width, height: 16 })
const figure = { size: 80, tall: 1.3 }

it.each([
  ["nothing near", [], "", "left"],
  ["a name over the left end", [words(20, 60)], "", "right"],
  ["a long name over both ends", [words(20, 170)], "", ""],
  ["a name higher than she reaches", [words(20, 170, 70)], "", "left"],
  ["she stays where she stands when both ends are free", [], "right", "right"],
  ["she changes the end when a name comes over hers", [words(120, 60)], "right", "left"],
])("covers no words of another card: %s", (_, taken, now, end) => {
  expect(freePlace(card, figure, taken, now)?.side || "").toBe(end)
})

it.each([
  ["on the upper edge", { side: "left" }, { y: 130 }, true],
  ["at the other end of the edge", { side: "right" }, { y: 130 }, false],
  ["beside the card she stands in", { side: "right", inside: true }, { y: 276 }, false],
  ["over the card she stands in", { side: "right", inside: true }, { x: 100, y: 260 }, true],
])("a dragged card comes under her or not: %s", (_, at, dragged, under) => {
  const other = { x: 0, width: 90, height: 60, ...dragged }
  expect(isUnder([other], card, { ...figure, out: 0, ...at })).toBe(under)
})

it("stands on the edge of a group, above its head, over a card of the first row only", () => {
  const group = { x: -20, y: 156, width: 260, height: 320 }
  const head = { x: group.x, y: group.y + 2, width: group.width, height: 36 }
  expect(freePlace(card, figure, [head])).toBe(null)
  const lift = edgeAbove(card, [{ ...group, x: 400 }, group])
  expect(freePlace({ ...card, y: card.y - lift }, figure, [head])).toEqual({ side: "left", out: 0 })
  expect(edgeAbove({ ...card, y: card.y + 120 }, [group])).toBe(0)
  expect(edgeAbove(card, [{ ...group, x: 400 }])).toBe(0)
})

it("counts the helpers beside her", () => {
  const near = [words(100, 30, 180)]
  expect(freePlace(card, figure, near)).toEqual({ side: "left", out: 0 })
  expect(freePlace(card, { ...figure, beside: 46, low: 32 }, near)).toBe(null)
})

it.each([
  [2, 80],
  [1, 80],
  [0.8, 80],
  [0.5, 128],
])("at zoom %s she is %s units large, never under 64 px", (zoom, size) => {
  expect(sizeAt(zoom)).toBe(size)
})

const from = { x: 0, y: 0 }
const to = { x: 300, y: 200 }
const bent = [from, { x: 0, y: 100 }, { x: 300, y: 100 }, to]
it.each([
  ["orthogonal", "right", bent, [0, 20], [300, 180]],
  ["orthogonal", "down", bent, [0, 20], [300, 180]],
  ["curved", "right", null, [20, 0], [280, 200]],
  ["curved", "down", null, [0, 20], [300, 180]],
  ["straight", "right", null, [15, 10], [285, 190]],
])("covers no end of a line: %s to the %s", (line, direction, points, near, far) => {
  const ends = lineEnds({ ports: [from, to], points, line, direction })
  const holds = ([x, y]) =>
    ends.some((b) => x >= b.x && x <= b.x + b.width && y >= b.y && y <= b.y + b.height)
  expect([[0, 0], near, [300, 200], far].every(holds)).toBe(true)
  expect(holds([150, 100])).toBe(false)
})

it("stands beside a line that comes in from above", () => {
  const enters = (x) =>
    lineEnds({
      points: [
        { x, y: 0 },
        { x, y: 200 },
      ],
    })
  const at = (x, size = 80) => freePlace(card, { ...figure, size }, enters(x))
  expect(at(104)).toEqual({ side: "left", out: 0 })
  expect(at(60)).toEqual({ side: "right", out: 0 })
  expect(at(104, 110)).toEqual({ side: "left", out: 24 })
  expect(at(104, 200)).toBe(null)
})

it.each([
  [{ width: 460, height: 560 }, 1, 120],
  [{ width: 460, height: 560 }, 0.8, 150],
  [{ width: 460, height: 560 }, 0.6, 0],
  [{ width: 320, height: 560 }, 1, 0],
  [{ width: 460, height: 300 }, 1, 0],
  [null, 1, 0],
])("in an opened node of %o at zoom %s she is %s units large", (box, zoom, size) => {
  expect(sizeInNode(box, zoom)).toBe(size)
})

const column = (gap) => ({ ...card, y: card.y - card.height - gap })
const inCard = (others, more, held = []) =>
  placeInside(card, { size: 80, tall: 1.35, wide: 1.4, ...more }, 64, {
    others,
    held,
    words: [{ x: 12, y: 210, width: 60, height: 16 }],
  })
const port = { x: 201, y: 230, width: 14, height: 14 }
it.each([
  ["a wide gap", 60, {}, 76],
  ["a narrow one makes her smaller", 30, {}, 66],
  ["no room for a high loop", 10, {}, 0],
  ["but for a lower one", 10, { tall: 1.15 }, 68],
])("stands in her own card where another lies above: %s", (_, gap, more, size) => {
  const other = column(gap)
  const at = inCard([other], more, [port])
  expect(at?.size || 0).toBe(size)
  if (!at) return
  const top = card.y + card.height - size * (more.tall || 1.35)
  expect(top).toBeGreaterThanOrEqual(card.y - gap / 2)
  const right = card.x + card.width - INDENT + at.out
  expect(right + size * 0.2).toBeLessThanOrEqual(port.x)
  expect(right - size * 1.2).toBeGreaterThan(72)
})

it("is not in a card whose words leave her no room", () => {
  const words = [{ x: 12, y: 210, width: 130, height: 16 }]
  expect(placeInside(card, { size: 80 }, 64, { words })).toBe(null)
})

it.each([
  ["a wide card", 320, [], true],
  ["a narrow one", 160, [], false],
  ["a wide one with a chip there", 320, [{ x: 150, y: 255, width: 40, height: 14 }], false],
  ["a chip that she covers herself", 320, [{ x: 280, y: 255, width: 30, height: 14 }], true],
])(
  "takes her helpers into %s only where nothing is covered, at the same size",
  (_, width, soft, helpers) => {
    const words = [{ x: 12, y: 210, width: 60, height: 16 }]
    const she = { size: 64, tall: 1.15, wide: 1.2 }
    const at = (more) => placeInside({ ...card, width }, { ...she, ...more }, 64, { words, soft })
    expect(at({ beside: 96, low: 28 })).toEqual({ ...at({}), helpers })
  },
)
