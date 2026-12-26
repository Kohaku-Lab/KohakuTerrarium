// @vitest-environment node
import { describe, expect, it } from "vitest"

import { DIRECTIONS, portPoint, portSide, withPorts } from "@/features/graph/model/ports"
import { buildGraphModel } from "@/features/graph/model/data/model"
import { DEFAULT_LAYERS, projectGraph } from "@/features/graph/model/data/projection"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { groupBackdrops } from "@/features/graph/model/layout/place/elk"
import { buildFlowInput } from "@/features/graph/model/views/flow"
import { directionOf, labelsOn, portRoutes, throughPorts, withHeadroom } from "./ports"
import { portRoute } from "./way"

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

it("a line between two ports of nearly the same height goes around the node between them", () => {
  const [from, to] = [
    { x: 208, y: 40 },
    { x: 600, y: 40.6 },
  ]
  const between = creature(300, 0)
  const points = portRoute(from, to, "right", [between])
  expect(points.slice(1).some((p, i) => through([points[i], p], between))).toBe(false)
  expect([points[0], points.at(-1)]).toEqual([from, to])
})

it.each([12, 60, 130])(
  "a line led on while its node is dragged %s px keeps room for its ends",
  (by) => {
    const [from, to] = [
      { x: 208, y: 40 },
      { x: 600, y: 340 },
    ]
    const had = portRoute(from, to, "right", [creature(0, 0), creature(600, 300)])
    const moved = { x: from.x + by, y: from.y + 30 }
    const points = portRoute(
      moved,
      to,
      "right",
      [creature(by, 30), creature(600, 300)],
      undefined,
      [...had.slice(0, 1), ...had.slice(1).map((p, i) => (i < 2 ? { ...p, x: 220 } : p))],
    )
    expect(points[0]).toEqual(moved)
    expect(points[1].x - moved.x).toBeGreaterThanOrEqual(16)
    expect(to.x - points.at(-2).x).toBeGreaterThanOrEqual(16)
  },
)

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
  // The straight way over the head, as a layout without ports may have it.
  const [from, to] = lines[1].ends.map((end) => portPoint(boxes.get(end.id), end, "down"))
  const around = [
    [from.x, 400],
    [-50, 400],
    [-50, -90],
    [to.x, -90],
  ]
  const over = [from, ...around.map(([x, y]) => ({ x, y })), to]
  const routes = portRoutes(lines, boxes, new Map([["a-lead", over]]), "down", { groups })
  const [frame] = groupBackdrops(groups, boxes)
  const head = { ...frame, height: 36 }
  for (const [id, points] of routes)
    for (const [i, p] of points.slice(1).entries())
      expect(through([points[i], p], head), `${id} over the head`).toBe(false)
})

it("no line runs along the frame of a group", () => {
  const boxes = new Map([
    ["lead", creature(0, 0)],
    ["a", creature(-40, 300)],
    ["b", creature(-40, 600)],
  ])
  const team = ["lead", "a", "b"].map((id) => ({ id, kind: "creature" }))
  const edges = ["a", "b"].map((id) => ({ id, kind: "wire", source: "lead", target: id }))
  const groups = [{ id: "g", creatureIds: ["lead"], channelIds: [] }]
  const routes = portRoutes(
    withPorts({ nodes: team, edges }, boxes, "right"),
    boxes,
    new Map(),
    "right",
    { groups },
  )
  const [frame] = groupBackdrops(groups, boxes)
  const side = frame.x + frame.width
  for (const [id, points] of routes)
    for (const [i, p] of points.slice(1).entries())
      if (p.x === points[i].x) expect(Math.abs(p.x - side), id).toBeGreaterThan(5)
})

describe("a speaker that is not the first of its team", () => {
  const says = (name, extra) => ({
    creature_id: name,
    name,
    running: true,
    is_privileged: true,
    ...extra,
  })
  const snapshot = {
    graph_id: "g",
    creatures: [
      says("tester", { home_node: "one", listen_channels: ["design"], send_channels: [] }),
      says("architect", { home_node: "_host", listen_channels: [], send_channels: ["design"] }),
      says("painter", { home_node: "two", listen_channels: ["design"], send_channels: [] }),
    ],
    channels: [{ name: "design" }],
  }
  const model = buildGraphModel({ graphs: [snapshot] })
  const shown = (channelMode) =>
    projectGraph(model, { sessionId: "g", groupBy: "auto", channelMode, layers: DEFAULT_LAYERS })

  it.each([0.45, 1.44, 1.9])("Network at aspect %s: no line turns back", async (aspect) => {
    const projection = { ...shown("node"), ports: true }
    const laid = await layoutGraph(projection, "network", { aspect })
    const { boxes, routes, chosen } = throughPorts(projection, laid, { aspect })
    const along = directionOf(chosen) === "down" ? "y" : "x"
    for (const e of withPorts(projection, boxes, directionOf(chosen))) {
      const way = routes.get(e.id).map((p) => p[along])
      expect(way, e.id).toEqual([...way].sort((a, b) => a - b))
    }
  })

  it("Flow draws who speaks to whom though all are privileged", () => {
    const { nodes: cards, edges: lines, groups } = buildFlowInput(shown("inline"))
    expect(cards.map((n) => n.kind)).toEqual(["stage", "stage", "stage"])
    expect(groups).toEqual([])
    const name = (id) => cards.find((n) => n.id === id).creature.name
    const said = lines.map((e) => `${name(e.source)} ${e.layoutLabel} ${name(e.target)}`)
    expect(said.sort()).toEqual(["architect design painter", "architect design tester"])
  })
})

describe("the Flow view", () => {
  const member = (name, listen, send, more = {}) => ({
    creature_id: name,
    name,
    running: true,
    listen_channels: listen,
    send_channels: send,
    ...more,
  })
  // Work goes from two coders to two reviewers and back, and a wire runs beside a channel.
  const snapshot = {
    graph_id: "g",
    creatures: [
      member("lead", ["report"], ["tasks"], { is_privileged: true }),
      member("coder-a", ["tasks", "review"], ["patches"]),
      member("coder-b", ["tasks", "review"], ["patches"]),
      member("reviewer-a", ["patches"], ["review", "results"]),
      member("reviewer-b", ["patches"], ["review", "results"]),
      member("writer", ["results"], ["report"]),
    ],
    channels: ["tasks", "patches", "review", "results", "report"].map((name) => ({ name })),
    output_edges: [
      { edge_id: "w", from: "reviewer-a", to_creature_id: "writer" },
      { edge_id: "p", from: "writer", to_creature_id: "lead", with_content: false },
    ],
  }
  const projection = projectGraph(buildGraphModel({ graphs: [snapshot] }), {
    sessionId: "g",
    channelMode: "inline",
    layers: DEFAULT_LAYERS,
  })

  it.each([
    ["chips", 2.2],
    ["chips", 0.4],
    ["pair", 2.2],
    ["bundle", 0.4],
  ])("privileged links as %s at aspect %s: from port to port", async (privilegedLinks, aspect) => {
    const input = buildFlowInput(projection, { privilegedLinks })
    const { boxes, routes, chosen, metrics } = throughPorts(
      input,
      await layoutGraph(input, "flow", { aspect }),
      { aspect },
    )
    const direction = directionOf(chosen)
    expect(direction).toBe(aspect > 1 ? "right" : "down")
    expect(metrics.nodeHits).toBe(0)
    const lines = withPorts(input, boxes, direction).filter((e) => !e.layoutOnly)
    for (const e of lines) {
      const points = routes.get(e.id)
      const ends = [
        { id: e.source, port: e.kind === "wire" ? "give" : "say" },
        { id: e.target, port: e.kind === "wire" ? "take" : "hear" },
      ].map(({ id, port }, i) => {
        const { kind } = input.nodes.find((n) => n.id === id)
        const own = { kind, port: kind === "stage" ? port : ["out", "in"][i] }
        return portPoint(boxes.get(id), own, direction)
      })
      expect([points[0], points.at(-1)], e.id).toEqual(ends)
    }
    // What goes to a privileged creature is named where it leaves.
    const report = labelsOn({ ...input, edges: lines }, boxes, routes).labels.get("out:lead:writer")
    if (report) {
      const [start, end] = [routes.get("out:lead:writer")[0], routes.get("out:lead:writer").at(-1)]
      const away = (p) => Math.abs(p.x - report.x) + Math.abs(p.y - report.y)
      expect(away(start)).toBeLessThan(away(end))
    }
    expect(!!report, "the report has a text of its own").toBe(privilegedLinks !== "chips")
    // Every handoff has its text on its own line or on the stretch it shares, and fewer texts than lines do.
    const { labels, hits } = labelsOn({ ...input, edges: lines }, boxes, routes)
    expect(hits).toBe(0)
    const handoffs = lines.filter((e) => e.kind === "via")
    const named = handoffs.filter((e) => labels.has(e.id))
    expect(named.length).toBeLessThan(handoffs.length)
    for (const e of handoffs) {
      const [own] = routes.get(e.id)
      const near = named.filter((o) => o.layoutLabel === e.layoutLabel)
      const lies = near.some((o) => labels.has(o.id) && touches(routes.get(e.id), labels.get(o.id)))
      expect(lies, `${e.id} from ${own.x},${own.y} is named`).toBe(true)
    }
  })

  /** Whether the route passes the label or its rim. */
  function touches(points, { x, y }) {
    const box = { x: x - 40, y: y - 16, width: 80, height: 32 }
    return points.slice(1).some((p, i) => through([points[i], p], box))
  }
})
