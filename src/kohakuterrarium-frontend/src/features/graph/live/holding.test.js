// @vitest-environment node
import { describe, expect, it } from "vitest"

import { directionOf, heldRoutes, portRoutes } from "@/features/graph/model/layout/route/ports"
import { portPoint, withPorts } from "@/features/graph/model/ports"
import { stage } from "@/features/graph/testing/dragging"
import {
  jumpOf,
  offMiddle,
  roomOfBends,
  roomOfStretches,
} from "@/features/graph/testing/steadiness"
import { TEAMS } from "@/features/graph/testing/teams"

const STEP = 4
const STEPS = 100
/** A bend that goes farther than this at one step of the drag is a line that took another way. */
const CHANGED = 24
const WAYS = [
  [1, 0],
  [0, 1],
  [-1, 0],
  [0, -1],
]

const share = (list, part) => [...list].sort((a, b) => a - b)[Math.floor(list.length * part)] ?? 0

/** What the lines of a team do while its busiest, a middling and its quietest node are dragged 400 px each way. */
async function dragged(team, view, opened) {
  const probe = await stage(TEAMS[team], view)
  const count = new Map()
  for (const { ends } of probe.lines().values())
    for (const id of ends) count.set(id, (count.get(id) || 0) + 1)
  const ids = [...count].sort((a, b) => b[1] - a[1]).map(([id]) => id)
  const nodes = new Set([ids[0], ids[ids.length >> 1], ids.at(-1)])
  const seen = { lines: probe.lines().size, drags: 0, changes: 0, back: 0, steady: [], drops: [] }
  for (const id of nodes)
    for (const [dx, dy] of WAYS) {
      const s = await stage(TEAMS[team], view)
      if (opened) s.open(ids[1])
      const start = s.boxes().get(id)
      const had = new Map()
      let last = s.lines()
      const compare = (now, step) => {
        const jumps = [...now].map(([line, { points }]) => {
          const old = last.get(line).points
          const far = jumpOf(old, points)
          if (far <= CHANGED) return far
          const ways = had.get(line) || []
          if (ways.some((w) => step - w.step <= 10 && jumpOf(w.points, points) < 60)) seen.back++
          had.set(line, [...ways, { step, points: old }])
          seen.changes++
          return 0
        })
        last = now
        return Math.max(...jumps)
      }
      for (let k = 1; k <= STEPS; k++) {
        s.dragTo(id, { x: start.x + dx * STEP * k, y: start.y + dy * STEP * k })
        seen.steady.push(compare(s.lines(), k))
      }
      const dropped = s.boxes()
      s.drop()
      const before = last
      const now = s.lines()
      const still = [...s.boxes()].every(([key, b]) => {
        const a = dropped.get(key)
        return a.x === b.x && a.y === b.y
      })
      if (still)
        seen.drops.push(...[...now].map(([l, { points }]) => jumpOf(before.get(l).points, points)))
      seen.drags++
    }
  return seen
}

describe("while a node is dragged", () => {
  it.each([
    ["two", "network", false, 0.9],
    ["five", "network", false, 0.4],
    ["twelve", "network", false, 0.25],
    ["twelve", "network", true, 0.25],
    ["thirty", "network", false, 0.18],
    ["five", "flow", false, 0.4],
    ["twelve", "flow", false, 0.25],
    ["twelve", "flow", true, 0.35],
    ["thirty", "flow", false, 0.08],
  ])(
    "%s creatures in %s, one opened: %s: bends go as far as the node, and lines seldom change their way",
    async (team, view, opened, changes) => {
      const seen = await dragged(team, view, opened)
      expect(share(seen.steady, 0.5)).toBeLessThanOrEqual(STEP)
      expect(share(seen.steady, 0.95)).toBeLessThanOrEqual(3 * STEP)
      expect(seen.changes / seen.drags / seen.lines).toBeLessThan(changes)
      expect(seen.back / seen.drags).toBeLessThan(1)
      expect(Math.max(...seen.drops), "at the drop").toBe(0)
    },
    120000,
  )
})

it.each([
  ["five", "network", 28],
  ["twelve", "network", 38],
  ["thirty", "network", 28],
  ["five", "flow", 40],
  ["twelve", "flow", 60],
  ["thirty", "flow", 34],
])("%s creatures in %s: bends stand in the free space between nodes", async (team, view, room) => {
  const s = await stage(TEAMS[team], view)
  expect(share(roomOfBends(s.lines(), s.boxes()), 0.1)).toBeGreaterThanOrEqual(room)
  expect(share(offMiddle(s.lines(), s.boxes()), 0.5)).toBeLessThan(0.6)
})

it("no line runs through the slit between the title of a group and its cards", async () => {
  const s = await stage(TEAMS.twelve, "network", 2.1)
  expect(s.groups.some((g) => !g.collapsed)).toBe(true)
  expect(Math.min(...roomOfStretches(s.lines(), s.boxes()))).toBeGreaterThan(8)
})

describe("lines that hold their way", () => {
  const boxes = new Map([
    ["a", { x: 0, y: 0, width: 208, height: 76 }],
    ["b", { x: 60, y: 300, width: 208, height: 76 }],
    ["talk", { x: 400, y: 150, width: 152, height: 34 }],
  ])
  const nodes = [
    { id: "a", kind: "creature" },
    { id: "b", kind: "creature" },
    { id: "talk", kind: "channel" },
  ]
  const says = { id: "a-talk", kind: "channel", mode: "send", source: "a", target: "talk" }
  const wire = { id: "a-b", kind: "wire", source: "a", target: "b" }
  const direction = directionOf("layered-down")
  const led = (edges, at = boxes) => withPorts({ nodes, edges }, at, direction)
  const drawn = portRoutes(led([says, wire]), boxes, new Map(), direction)

  it("come to their new ports when their direction changes and no node moves", () => {
    const [heard] = led([{ ...says, mode: "listen" }, wire])
    const routes = heldRoutes([heard, led([wire])[0]], boxes, drawn, boxes, direction)
    const [from, to] = heard.ends.map((end) => portPoint(boxes.get(end.id), end, direction))
    expect([routes.get(says.id)[0], routes.get(says.id).at(-1)]).toEqual([from, to])
    expect(routes.get(wire.id)).toEqual(drawn.get(wire.id))
  })

  it("stay beside one that is new", () => {
    const old = portRoutes(led([says]), boxes, new Map(), direction)
    const routes = heldRoutes(led([says, wire]), boxes, old, boxes, direction)
    expect(jumpOf(old.get(says.id), routes.get(says.id))).toBeLessThanOrEqual(10)
    expect(routes.get(wire.id).length).toBeGreaterThan(1)
  })

  it("and join no ports keep what they were laid out with until their nodes move", () => {
    const spawned = { id: "a>b", kind: "lineage", source: "a", target: "b" }
    const own = [
      { x: 104, y: 76 },
      { x: 104, y: 300 },
    ]
    const all = new Map(drawn).set(spawned.id, own)
    const edges = [...led([says, wire]), spawned]
    const moved = (id, x) => new Map(boxes).set(id, { ...boxes.get(id), x })
    expect(heldRoutes(edges, moved("talk", 440), all, boxes, direction).get(spawned.id)).toBe(own)
    expect(heldRoutes(edges, moved("b", 90), all, boxes, direction).has(spawned.id)).toBe(false)
  })
})
