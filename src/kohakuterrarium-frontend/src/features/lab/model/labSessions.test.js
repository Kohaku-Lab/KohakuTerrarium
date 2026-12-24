import { describe, expect, it } from "vitest"

import { buildGraphModel } from "@/features/graph/model/data/model"

import { TILE, buildSessions, graphHeights, sessionStatus, tileColumns } from "./labSessions"

const creature = (id, extra = {}) => ({
  creature_id: id,
  name: id,
  running: true,
  listen_channels: [],
  send_channels: [],
  ...extra,
})

describe("lab sessions", () => {
  it("lists each session's creatures privileged first, its channels and edges, and its most urgent status", () => {
    const model = buildGraphModel({
      graphs: [
        {
          graph_id: "a",
          name: "alpha",
          session_name: "alpha_ab12",
          channels: [{ name: "tasks" }],
          creatures: [
            creature("w1", { is_processing: true, send_channels: ["tasks"] }),
            creature("boss", { is_privileged: true }),
            creature("w2", { home_node: "gpu", listen_channels: ["tasks"] }),
          ],
          output_edges: [{ edge_id: "e1", from: "w1", to: "w2" }],
        },
        { graph_id: "b", creatures: [creature("solo", { running: false })] },
      ],
    })
    const sessions = buildSessions(model)
    expect(sessions.map((s) => [s.id, s.name, s.savedName, s.hosts, s.status, s.size])).toEqual([
      ["a", "alpha", "alpha_ab12", ["_host", "gpu"], "busy", 3],
      ["b", "b", "", ["_host"], "stopped", 1],
    ])
    expect(sessions[0].creatures.map((c) => c.id)).toEqual(["boss", "w1", "w2"])
    expect(sessions[0].channels.map((c) => c.name)).toEqual(["tasks"])
    expect(sessions[0].counts).toEqual({ busy: 1, idle: 2 })
    expect(sessions[0].channelIds).toEqual(["ch:a:tasks"])
    expect(new Set(sessions[0].edges.map((e) => e.kind))).toEqual(new Set(["channel", "wire"]))
    expect(sessions[0].edges.every((e) => e.sessionId === "a")).toBe(true)
    expect(sessions[1].edges).toEqual([])
  })

  it("counts who waits for the user apart from who works", () => {
    const creatures = [
      creature("w1", { is_processing: true }),
      creature("w2", { is_processing: true, turn: { state: "waiting" } }),
    ]
    const [session] = buildSessions(buildGraphModel({ graphs: [{ graph_id: "a", creatures }] }))
    expect(session.counts).toEqual({ busy: 1, asks: 1 })
  })

  it("says that a session waits for a model's service only while nobody else in it works", () => {
    const outage = { service: "relay", at: "2026-01-01T00:00:00Z", try: 1, of: 20, who: "" }
    const working = (id, told) =>
      creature(id, { is_processing: true, turn: { state: "running", outage: told } })
    const flags = (...creatures) =>
      buildSessions(buildGraphModel({ graphs: [{ graph_id: "a", creatures }] }))[0].outage
    expect(flags(working("w1", outage), creature("w2"))).toBe(true)
    expect(flags(working("w1", outage), working("w2", null))).toBe(false)
    // Only a sub-agent of it waits: the creature itself is at work.
    expect(flags(working("w1", { ...outage, who: "explore" }))).toBe(false)
    expect(flags(creature("w1"))).toBe(false)
  })

  it("ranks error over busy over paused over idle over stopped", () => {
    expect(sessionStatus([{ status: "idle" }, { status: "error" }, { status: "busy" }])).toBe(
      "error",
    )
    expect(sessionStatus([{ status: "idle" }, { status: "paused" }])).toBe("paused")
    expect(sessionStatus([])).toBe("stopped")
    expect(sessionStatus([{ status: "away" }, { status: "stopped" }])).toBe("stopped")
    expect(sessionStatus([{ status: "away" }])).toBe("away")
  })

  it("fits as many columns as the grid", () => {
    const w = 3 * TILE.minWidth + 2 * TILE.gap
    expect([w, w - 1, 10].map(tileColumns)).toEqual([3, 2, 1])
  })

  it("gives a creature alone a low graph, except in a row with a team", () => {
    const solo = { size: 1, channels: [] }
    const team = { size: 3, channels: [] }
    const wired = { size: 1, channels: [{}] }
    const { graph, graphLow } = TILE
    expect(graphHeights([solo, team, solo, solo, solo], 2)).toEqual([
      graph,
      graph,
      graphLow,
      graphLow,
      graphLow,
    ])
    expect(graphHeights([solo, wired], 1)).toEqual([graphLow, graph])
    expect(graphHeights([], 3)).toEqual([])
  })
})
