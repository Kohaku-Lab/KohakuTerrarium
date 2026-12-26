// @vitest-environment node
import { describe, expect, it } from "vitest"

import { groupBackdrops, sizeOf } from "@/features/graph/model/layout/place/elk"
import { isFew, joined } from "@/features/graph/model/layout/place/join"

const apart = (a, b) =>
  a.x >= b.x + b.width || b.x >= a.x + a.width || a.y >= b.y + b.height || b.y >= a.y + a.height

const card = (id, parent) => ({ id, kind: "creature", parent, creature: { id } })
const { width, height } = sizeOf(card("a", "g"))
const place = (x, y) => ({ x, y, width, height })

/** Two frames beside each other, `rows` cards in each. */
function team(rows, between) {
  const nodes = []
  const boxes = new Map()
  const groups = ["left", "right"].map((id, column) => {
    const creatureIds = Array.from({ length: rows }, (_, i) => `${id}-${i}`)
    creatureIds.forEach((c, i) => {
      nodes.push(card(c, id))
      boxes.set(c, place(column * (width + between), i * (height + 36)))
    })
    return { id, kind: "host", creatureIds, channelIds: [], collapsed: false }
  })
  return { nodes, boxes, groups, edges: [] }
}

describe("joined", () => {
  it.each(["left", "right"])("seats a newcomer in its own frame (%s), clear of all else", (id) => {
    const { nodes, boxes, groups, edges } = team(5, 300)
    const own = groups.find((g) => g.id === id)
    own.creatureIds.push("new")
    const all = joined({ nodes: [...nodes, card("new", id)], groups, edges }, boxes)
    for (const [known, box] of boxes) {
      expect(all.get(known)).toEqual(box)
      expect(apart(all.get("new"), box)).toBe(true)
    }
    const [one, two] = groupBackdrops(groups, all)
    expect(apart(one, two)).toBe(true)
  })

  it("seats a newcomer where the drawing does not grow, though its lines are longer there", () => {
    const { nodes, boxes, groups } = team(5, 300)
    const last = groups[1].creatureIds.at(-1)
    boxes.delete(last)
    const top = groups[0].creatureIds[0]
    const edges = [{ id: "e", source: last, target: top }]
    const all = joined({ nodes, groups, edges }, boxes)
    expect(all.get(last).y).toBe(all.get(groups[0].creatureIds[4]).y)
  })

  it("has no place for the first of a kind", () => {
    const { nodes, boxes, groups, edges } = team(2, 300)
    expect(joined({ nodes: [...nodes, card("alone", null)], groups, edges }, boxes)).toBe(null)
  })

  it("leaves a small team to be arranged anew", () => {
    expect([isFew(1, 4), isFew(1, 24), isFew(12, 34)]).toEqual([false, true, false])
  })
})
