import { describe, expect, it } from "vitest"

import { lastRows, phoneGraph } from "./phoneGraph"
import { buildGraphModel, channelNodeId } from "@/features/graph/model/data/model"

const creature = (id, extra = {}) => ({
  creature_id: id,
  name: id,
  running: true,
  listen_channels: [],
  send_channels: [],
  ...extra,
})

const model = buildGraphModel({
  graphs: [
    {
      graph_id: "g1",
      name: "team",
      channels: [{ name: "empty" }],
      creatures: [
        creature("coder", { send_channels: ["talk"], listen_channels: ["talk"] }),
        creature("tester", { listen_channels: ["talk"] }),
        creature("loner"),
        creature("lead", { send_channels: ["talk"] }),
      ],
      output_edges: [
        { edge_id: "e1", from: "coder", to_creature_id: "tester" },
        { edge_id: "e2", from: "coder", to_creature_id: "lead" },
      ],
    },
    { graph_id: "g2", name: "other", creatures: [creature("stranger")], output_edges: [] },
  ],
})
const names = (graph) => graph.columns.map((column) => column.creature.name)
const row = (graph, id) => graph.rows.find((r) => r.id === id)

describe("phoneGraph", () => {
  it("puts the creatures of one session in the given order, the rest after them", () => {
    expect(names(phoneGraph(model, "g1", { order: ["lead", "coder"] }))).toEqual([
      "lead",
      "coder",
      "tester",
      "loner",
    ])
    expect(names(phoneGraph(model, "g1"))).toEqual(["coder", "tester", "loner", "lead"])
  })

  it("says on a channel's row who sends and who listens, and how far its line goes", () => {
    const graph = phoneGraph(model, "g1", { order: ["lead"] })
    expect(row(graph, channelNodeId("g1", "talk"))).toMatchObject({
      from: 0,
      to: 2,
      cells: [
        { col: 0, send: true, listen: false },
        { col: 1, send: true, listen: true },
        { col: 2, send: false, listen: true },
      ],
    })
    expect(row(graph, channelNodeId("g1", "empty"))).toMatchObject({ cells: [], from: null })
  })

  it("gives a creature's output wires one row that reaches from it both ways", () => {
    const graph = phoneGraph(model, "g1", { order: ["lead", "coder", "tester"] })
    expect(row(graph, "wire:coder")).toMatchObject({
      source: 1,
      from: 0,
      to: 2,
      cells: [{ col: 0 }, { col: 2 }],
    })
  })

  it("dims what the focused creature is not linked to", () => {
    const graph = phoneGraph(model, "g1", { focusId: "tester" })
    expect(graph.columns.map((c) => [c.creature.name, c.dim])).toEqual([
      ["coder", false],
      ["tester", false],
      ["loner", true],
      ["lead", false],
    ])
    expect(row(graph, channelNodeId("g1", "talk")).dim).toBe(false)
    expect(row(graph, channelNodeId("g1", "empty")).dim).toBe(true)
    expect(row(graph, "wire:coder")).toMatchObject({
      dim: false,
      cells: [{ dim: false }, { dim: true }],
    })
  })

  it("lets a creature's line end at the last row that reaches it", () => {
    const graph = phoneGraph(model, "g1")
    const wire = graph.rows.findIndex((r) => r.id === "wire:coder")
    expect(lastRows(graph)).toEqual([wire, wire, -1, wire])
  })
})
