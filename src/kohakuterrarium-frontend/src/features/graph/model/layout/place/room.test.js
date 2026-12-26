// @vitest-environment node
import { describe, expect, it } from "vitest"

import { closedPlace, stretched, withRoom } from "./room"

const node = (id, x, y, open = null) => ({ id, x, y, width: 260, height: 140, open })
const BIG = { width: 460, height: 560 }

const touching = (boxes) => {
  const list = [...boxes.entries()]
  return list.flatMap(([a, p], i) =>
    list
      .slice(i + 1)
      .filter(
        ([, q]) =>
          p.x < q.x + q.width &&
          q.x < p.x + p.width &&
          p.y < q.y + q.height &&
          q.y < p.y + p.height,
      )
      .map(([b]) => `${a} over ${b}`),
  )
}

describe("room for opened nodes", () => {
  const grid = [0, 1, 2].flatMap((c) => [0, 1, 2].map((r) => node(`${c}${r}`, c * 340, r * 180)))

  it.each([["00"], ["11"], ["22"], ["00", "11"], ["01", "02", "12"]])(
    "nothing lies over another when %s opens",
    (...ids) => {
      const shown = withRoom(grid.map((n) => (ids.includes(n.id) ? { ...n, open: BIG } : n)))
      expect(touching(shown)).toEqual([])
    },
  )

  it("a drop shows the node where it was let go, also between opened ones", () => {
    const nodes = [node("a", 0, 0, BIG), node("b", 340, 0), node("c", 680, 0)]
    const place = closedPlace(nodes, "c", { x: 1200, y: 300 })
    const shown = withRoom(nodes.map((n) => (n.id === "c" ? { ...n, ...place } : n)))
    expect(shown.get("c").x).toBeCloseTo(1200, 0)
    expect(shown.get("c").y).toBeCloseTo(300, 0)
  })
})

describe("a laid route of nodes that were moved or opened", () => {
  const LEFT = { x: 0, y: 0, width: 200, height: 60 }
  const RIGHT = { x: 400, y: 100, width: 200, height: 60 }
  const turned = [
    { x: 200, y: 20 },
    { x: 300, y: 20 },
    { x: 300, y: 130 },
    { x: 400, y: 130 },
  ]
  const straight = [
    { x: 200, y: 50 },
    { x: 400, y: 50 },
  ]
  const beside = { ...RIGHT, y: 10 }
  const opened = (b) => ({ ...b, ...BIG })
  const lower = (b) => ({ ...b, y: b.y + 500 })

  it.each([
    [
      "the first is open",
      turned,
      [LEFT, opened(LEFT)],
      [RIGHT, { ...RIGHT, x: 660 }],
      [460, 20],
      [660, 130],
    ],
    ["the last is open", turned, [LEFT, LEFT], [RIGHT, opened(RIGHT)], [200, 20], [400, 130]],
    ["the last made room", turned, [LEFT, LEFT], [RIGHT, lower(RIGHT)], [200, 20], [400, 630]],
    ["both made room", turned, [LEFT, lower(LEFT)], [RIGHT, lower(RIGHT)], [200, 520], [400, 630]],
    ["a straight one", straight, [LEFT, LEFT], [beside, lower(beside)], [200, 50], [400, 550]],
  ])(
    "%s: it stays right-angled and keeps its place on both",
    (_, route, first, last, start, end) => {
      const { points } = stretched(route, null, [first, last])
      const at = (p) => [p.x, p.y]
      expect([at(points[0]), at(points.at(-1))]).toEqual([start, end])
      for (const [i, p] of points.slice(1).entries())
        expect(p.x === points[i].x || p.y === points[i].y, JSON.stringify(points)).toBe(true)
    },
  )
})
