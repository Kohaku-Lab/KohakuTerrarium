import { describe, expect, it } from "vitest"

import { closedPlace, withRoom } from "./room"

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
