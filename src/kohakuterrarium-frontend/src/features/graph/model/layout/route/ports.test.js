import { describe, expect, it } from "vitest"

import { DIRECTIONS, portPoint, portSide, withPorts } from "@/features/graph/model/ports"
import { groupBackdrops } from "@/features/graph/model/layout/place/elk"
import { portRoutes, withHeadroom } from "./ports"

const creature = (x, y, height = 76) => ({ x, y, width: 208, height })
const channel = (x, y) => ({ x, y, width: 152, height: 34 })
const nodes = ["a", "b", "c"].map((id) => ({ id, kind: "creature" }))
nodes.push({ id: "ch", kind: "channel" })
const edges = [
  { id: "a-ch", kind: "channel", mode: "send", source: "a", target: "ch" },
  { id: "b-ch", kind: "channel", mode: "both", source: "b", target: "ch" },
  { id: "c-ch", kind: "channel", mode: "listen", source: "c", target: "ch" },
  { id: "a-b", kind: "wire", source: "a", target: "b" },
  { id: "c-a", kind: "wire", source: "c", target: "a" },
]

const PLACES = {
  "one below the other": [creature(0, 0), creature(-28, 220), creature(10, 374), channel(28, 130)],
  "one beside the other": [creature(0, 0), creature(300, 0), creature(600, 0), channel(300, 200)],
  "against the direction": [
    creature(600, 400),
    creature(300, 200),
    creature(0, 0),
    channel(300, 60),
  ],
  "a tall one opened between two": [
    creature(0, 0),
    creature(240, 0, 560),
    creature(740, 300),
    channel(740, 130),
  ],
  "a wide one opened between two": [
    creature(0, 0),
    { ...creature(-200, 120), width: 900 },
    creature(300, 420),
    channel(300, 300),
  ],
}
const VECTOR = { left: [1, 0], top: [0, 1], right: [1, 0], bottom: [0, 1] }

/** Whether the right-angled stretch runs through the inside of the box. */
const through = ([p, q], b) =>
  Math.max(p.x, q.x) > b.x + 3 &&
  Math.min(p.x, q.x) < b.x + b.width - 3 &&
  Math.max(p.y, q.y) > b.y + 3 &&
  Math.min(p.y, q.y) < b.y + b.height - 3

describe.each(DIRECTIONS)("lines between ports in a drawing that runs %s", (direction) => {
  it.each(Object.entries(PLACES))("%s: from port to port around every node", (_, places) => {
    const boxes = new Map(["a", "b", "c", "ch"].map((id, i) => [id, places[i]]))
    const lines = withPorts({ nodes, edges }, boxes, direction)
    const routes = portRoutes(lines, boxes, new Map(), direction)
    for (const line of lines) {
      const points = routes.get(line.id)
      const [from, to] = line.ends.map((end) => portPoint(boxes.get(end.id), end, direction))
      expect([points[0], points.at(-1)], line.id).toEqual([from, to])
      const stretches = points.slice(1).map((p, i) => [points[i], p])
      const way = ([p, q]) => [Math.sign(q.x - p.x), Math.sign(q.y - p.y)]
      const [out, into] = line.ends.map((end) => VECTOR[portSide(end.kind, end.port, direction)])
      expect(way(stretches[0]), `${line.id} leaves its port outwards`).toEqual(out)
      expect(way(stretches.at(-1)), `${line.id} enters its port`).toEqual(into)
      for (const s of stretches) {
        expect(s[0].x === s[1].x || s[0].y === s[1].y, `${line.id} is right-angled`).toBe(true)
        for (const [id, box] of boxes) expect(through(s, box), `${line.id} in ${id}`).toBe(false)
      }
    }
  })
})

describe("direct lines, which only say who may write to whom", () => {
  const ids = ["lead", "wall", "x", "y", "ch"]
  const team = ids.map((id) => ({ id, kind: id === "ch" ? "channel" : "creature" }))
  const boxes = new Map([
    ["lead", creature(300, 0)],
    ["wall", { ...creature(0, 200), width: 800 }],
    ["x", creature(100, 600)],
    ["y", creature(340, 600)],
    ["ch", channel(600, 480)],
  ])
  const speaks = { id: "lead-ch", kind: "channel", mode: "send", source: "lead", target: "ch" }
  const hears = { id: "y-ch", kind: "channel", mode: "listen", source: "y", target: "ch" }
  const direct = ["wall", "x", "y"].map((id) => ({
    id: `lead>${id}`,
    kind: "direct",
    source: "lead",
    target: id,
  }))
  const drawn = (edges) =>
    portRoutes(withPorts({ nodes: team, edges }, boxes, "down"), boxes, new Map(), "down")

  it("run together as far as they can and move no other line", () => {
    const routes = drawn([...direct, speaks, hears])
    const alone = drawn([speaks, hears])
    for (const { id } of [speaks, hears]) expect(routes.get(id), id).toEqual(alone.get(id))
    // Past the wide card both go down one column.
    const column = (id) => {
      const points = routes.get(id)
      return points.slice(1).find((p, i) => p.x === points[i].x && p.y - points[i].y > 200).x
    }
    expect(column("lead>x")).toBe(column("lead>y"))
  })
})

it("lines into a member of a group pass below the head of the group", () => {
  const boxes = new Map([
    ["lead", creature(300, 0)],
    ["a", creature(0, 300)],
    ["ch", channel(328, 220)],
  ])
  const team = [...boxes.keys()].map((id) => ({ id, kind: id === "ch" ? "channel" : "creature" }))
  const edges = [
    { id: "lead-ch", kind: "channel", mode: "listen", source: "lead", target: "ch" },
    { id: "a-lead", kind: "wire", source: "a", target: "lead" },
  ]
  const own = { id: "g", creatureIds: ["lead"], channelIds: [] }
  const groups = withHeadroom([own], "down")
  const lines = withPorts({ nodes: team, edges }, boxes, "down")
  const routes = portRoutes(lines, boxes, new Map(), "down", { groups })
  const [frame] = groupBackdrops(groups, boxes)
  const head = { ...frame, height: 36 }
  for (const [id, points] of routes)
    for (const [i, p] of points.slice(1).entries())
      expect(through([points[i], p], head), `${id} over the head`).toBe(false)
})
