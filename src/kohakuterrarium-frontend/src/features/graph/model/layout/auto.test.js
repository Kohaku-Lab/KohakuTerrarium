import { describe, expect, it } from "vitest"

import { buildGraphModel } from "@/features/graph/model/data/model"
import { DEFAULT_LAYERS, projectGraph } from "@/features/graph/model/data/projection"
import { generateSampleSnapshot } from "@/features/graph/model/data/sample"
import { buildFlowInput } from "@/features/graph/model/views/flow"
import { buildTierInput } from "@/features/graph/model/views/tiers"

import { CANDIDATES, layoutGraph } from "./auto"
import { fittedArea } from "./metrics"

describe("layout candidate selection", () => {
  it("tries every candidate for the view and keeps the cheapest", async () => {
    const model = buildGraphModel(generateSampleSnapshot("team"))
    const p = projectGraph(model, { sessionId: model.sessions[0].id })
    const result = await layoutGraph(p, "network")
    const scored = result.tried.filter((t) => t.metrics)
    const names = CANDIDATES.network.map((c) => c.name)
    // This team is all on one side of its channels, so it has no drawing with both.
    expect(scored.map((t) => t.name)).toEqual(names.filter((n) => !n.endsWith("-sides")))
    expect(result.metrics.cost).toBe(Math.min(...scored.map((t) => t.metrics.cost)))
    expect(result.chosen).toBe(scored.find((t) => t.metrics.cost === result.metrics.cost).name)
    expect(result.boxes.size).toBe(p.nodes.length)
  })

  it.each([
    ["here", "away"],
    ["away", "here"],
  ])(
    "stands a big team on both sides of its channel, its wire led on from %s",
    async (from, to) => {
      const machines = ["here", "away"]
      const creatures = machines.flatMap((host) =>
        Array.from({ length: 10 }, (_, i) => ({
          creature_id: `${host}-${i}`,
          name: `${host}-${i}`,
          running: true,
          home_node: host,
          listen_channels: ["all"],
          send_channels: ["all"],
        })),
      )
      const output_edges = [{ edge_id: "e", from: `${from}-1`, to_creature_id: `${to}-1` }]
      const model = buildGraphModel({
        graphs: [{ graph_id: "s", creatures, channels: [{ name: "all" }], output_edges }],
      })
      const p = projectGraph(model, { sessionId: "s", layers: DEFAULT_LAYERS })
      const { boxes } = await layoutGraph(p, "network", { aspect: 1.68 })
      const channel = boxes.get(p.nodes.find((n) => n.kind === "channel").id)
      for (let i = 0; i < 10; i += 1) {
        expect(boxes.get(`${from}-${i}`).x).toBeLessThan(channel.x)
        expect(boxes.get(`${to}-${i}`).x).toBeGreaterThan(channel.x)
      }
    },
  )

  it("draws many creatures without a flow in several columns", async () => {
    const creatures = Array.from({ length: 20 }, (_, i) => ({
      creature_id: `c${i}`,
      name: `c${i}`,
      running: true,
      parent_creature_id: i ? "c0" : null,
    }))
    const model = buildGraphModel({ graphs: [{ graph_id: "s", creatures }] })
    const p = projectGraph(model, { sessionId: "s", channelMode: "inline" })
    const { boxes } = await layoutGraph(buildFlowInput(p), "flow", { aspect: 1.68 })
    expect(new Set([...boxes.values()].map((b) => Math.round(b.x))).size).toBeGreaterThan(2)
  })

  it("picks the candidate whose shape matches the viewport", async () => {
    const names = ["a", "b", "c", "d", "e", "f", "g"]
    const chain = buildGraphModel({
      graphs: [
        {
          graph_id: "s",
          creatures: names.map((id) => ({ creature_id: id, name: id, running: true })),
          output_edges: names
            .slice(1)
            .map((to, i) => ({ edge_id: `e${i}`, from: names[i], to_creature_id: to })),
        },
      ],
    })
    const p = projectGraph(chain, { sessionId: "s" })
    const wide = await layoutGraph(p, "network", { aspect: 4 })
    const tall = await layoutGraph(p, "network", { aspect: 0.25 })
    expect(wide.metrics.aspect).toBeGreaterThan(1)
    expect(tall.metrics.aspect).toBeLessThan(1)
    for (const [r, aspect] of [
      [wide, 4],
      [tall, 0.25],
    ])
      expect(r.metrics.fitArea).toBeCloseTo(
        fittedArea(r.metrics.width, r.metrics.height, aspect),
        -2,
      )
  })

  it("lays out Tiers and Flow of samples with several privileged nodes, every candidate", async () => {
    for (const preset of ["team", "large", "fleet"]) {
      const model = buildGraphModel(generateSampleSnapshot(preset))
      const p = projectGraph(model, {
        sessionId: model.sessions.length === 1 ? model.sessions[0].id : null,
        channelMode: "inline",
        layers: { ...DEFAULT_LAYERS, control: true },
      })
      const tiers = await layoutGraph(buildTierInput(p), "tiers")
      expect(tiers.tried.filter((t) => t.error)).toEqual([])
      const flow = await layoutGraph(buildFlowInput(p), "flow")
      expect(flow.tried.filter((t) => t.error)).toEqual([])
    }
    // Six full multi-candidate layouts, the 48-creature sample among them.
  }, 30000)

  it("uses the view's own candidate list and falls back to network for an unknown mode", async () => {
    const model = buildGraphModel(generateSampleSnapshot("small"))
    const p = projectGraph(model, { sessionId: model.sessions[0].id })
    expect((await layoutGraph(p, "tiers")).tried.map((t) => t.name)).toEqual(
      CANDIDATES.tiers.map((c) => c.name),
    )
    const names = async (mode) => (await layoutGraph(p, mode)).tried.map((t) => t.name)
    expect(await names("nope")).toEqual(await names("network"))
  })
})
