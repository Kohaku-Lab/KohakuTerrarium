import { describe, expect, it } from "vitest"

import {
  HOST_SITE,
  buildGraphModel,
  channelNodeId,
  creatureStatus,
  indexModel,
  isDirectChannel,
  predictChannelRemoval,
  predictRemoval,
} from "./model"

function creature(id, extra = {}) {
  return {
    creature_id: id,
    name: id,
    running: true,
    listen_channels: [],
    send_channels: [],
    ...extra,
  }
}

const snapshot = {
  version: 9,
  graphs: [
    {
      graph_id: "g1",
      name: "team",
      node_id: "_host",
      channels: [{ name: "tasks", message_count: 4, description: "work items" }],
      creatures: [
        creature("lead", { is_privileged: true, send_channels: ["tasks"], is_processing: true }),
        creature("coder", {
          listen_channels: ["tasks"],
          send_channels: ["review"],
          parent_creature_id: "lead",
          home_node: "worker-1",
        }),
        creature("reviewer", {
          listen_channels: ["review", "tasks"],
          send_channels: ["tasks"],
          paused: true,
        }),
      ],
      output_edges: [
        {
          edge_id: "w1",
          from: "coder",
          to: "reviewer",
          to_creature_id: "reviewer",
          with_content: false,
          prompt: "p",
        },
        { edge_id: "w2", from: "reviewer", to: "lead" },
        { edge_id: "w3", from: "coder", to: "ghost" },
      ],
    },
    {
      graph_id: "g2",
      name: "solo",
      is_cluster: true,
      members: [{ node_id: "worker-2", graph_id: "g2_member" }],
      creatures: [creature("solo", { running: false })],
      channels: [],
      output_edges: [],
    },
  ],
}

describe("graph model", () => {
  it("maps backend lifecycle fields onto the five view states", () => {
    expect(creatureStatus({ running: true, is_processing: true })).toBe("busy")
    expect(creatureStatus({ running: true })).toBe("idle")
    expect(creatureStatus({ running: true, paused: true })).toBe("paused")
    expect(creatureStatus({ running: false })).toBe("stopped")
    expect(creatureStatus({ running: true, killed: true })).toBe("stopped")
    expect(creatureStatus({ status: "not_started" })).toBe("stopped")
    expect(creatureStatus({ status: "error", running: true })).toBe("error")
  })

  it("builds creatures, channels and every edge kind with resolved endpoints", () => {
    const model = buildGraphModel(snapshot)
    expect(model.sessions.map((s) => s.id)).toEqual(["g1", "g2"])
    const byName = Object.fromEntries(model.creatures.map((c) => [c.name, c]))
    expect(byName.lead.status).toBe("busy")
    expect(byName.lead.privileged).toBe(true)
    expect(byName.reviewer.status).toBe("paused")
    expect(byName.coder.hostId).toBe("worker-1")
    expect(byName.lead.hostId).toBe(HOST_SITE)

    const channels = Object.fromEntries(model.channels.map((c) => [c.name, c]))
    expect(Object.keys(channels).sort()).toEqual(["review", "tasks"])
    expect(channels.tasks.senders.sort()).toEqual(["lead", "reviewer"])
    expect(channels.tasks.listeners.sort()).toEqual(["coder", "reviewer"])
    expect(channels.review.messageCount).toBe(0)

    const modes = Object.fromEntries(
      model.edges
        .filter((e) => e.kind === "channel")
        .map((e) => [`${e.source}>${e.channelName}`, e.mode]),
    )
    expect(modes).toEqual({
      "lead>tasks": "send",
      "coder>tasks": "listen",
      "coder>review": "send",
      "reviewer>review": "listen",
      "reviewer>tasks": "both",
    })

    const wires = model.edges.filter((e) => e.kind === "wire")
    expect(wires.map((w) => [w.source, w.target, w.withContent])).toEqual([
      ["coder", "reviewer", false],
      ["reviewer", "lead", true],
    ])
    expect(
      model.edges.filter((e) => e.kind === "lineage").map((e) => [e.source, e.target]),
    ).toEqual([["lead", "coder"]])
  })

  it("marks a creature as the chat root only in a session that has a root", () => {
    const graph = (id, hasRoot) => ({
      graph_id: id,
      has_root: hasRoot,
      creatures: [
        creature(`${id}-boss`, { is_privileged: true, is_root: true }),
        creature(`${id}-peer`),
      ],
      channels: [],
      output_edges: [],
    })
    const model = buildGraphModel({
      version: 1,
      graphs: [graph("rooted", true), graph("peers", false)],
    })
    const byName = Object.fromEntries(model.creatures.map((c) => [c.name, c]))
    expect(byName["rooted-boss"].root).toBe(true)
    expect(byName["rooted-peer"].root).toBe(false)
    expect(byName["peers-boss"].root).toBe(false)
    expect(byName["peers-boss"].privileged).toBe(true)
  })

  it("prefers the canonical llm_name and carries backend token usage", () => {
    const model = buildGraphModel({
      version: 1,
      graphs: [
        {
          graph_id: "g",
          creatures: [
            creature("worker", {
              model: "gpt-5",
              llm_name: "openai/gpt-5",
              creature_class: "pkg.mod:Worker",
              locked_backend: "alpha",
              max_context: 200000,
              token_usage: { prompt: 9000, completion: 1000, cached: 0, total: 10000 },
              context_tokens: 4500,
            }),
            creature("fresh", { model: "raw-only" }),
          ],
          channels: [],
          output_edges: [],
        },
      ],
    })
    const byName = Object.fromEntries(model.creatures.map((c) => [c.name, c]))
    expect(byName.worker.model).toBe("openai/gpt-5")
    expect(byName.worker.tokens).toBe(10000)
    expect(byName.worker.contextTokens).toBe(4500)
    expect(byName.fresh.model).toBe("raw-only")
    expect([byName.worker.creatureClass, byName.worker.lockedBackend]).toEqual([
      "pkg.mod:Worker",
      "alpha",
    ])
    expect([byName.fresh.creatureClass, byName.fresh.lockedBackend]).toEqual([null, null])
    expect(byName.fresh.tokens).toBe(0)
  })

  it("maps cluster member graph ids back to the session and orders hosts host-first", () => {
    const model = buildGraphModel(snapshot)
    expect(model.memberToSession.g2_member).toBe("g2")
    expect(model.hosts).toEqual(["_host", "worker-1"])
    expect(model.sessions[0].hostIds).toEqual(["_host", "worker-1"])
  })

  it("indexes items for selection lookup", () => {
    const model = buildGraphModel(snapshot)
    const index = indexModel(model)
    expect(index.get("coder").kind).toBe("creature")
    expect(index.get(channelNodeId("g1", "tasks")).kind).toBe("channel")
    expect(index.get("session:g2").item.name).toBe("solo")
  })

  it("predicts the split a creature removal causes", () => {
    const linear = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          creatures: [
            creature("a", { send_channels: ["x"] }),
            creature("b", { listen_channels: ["x"], send_channels: ["y"] }),
            creature("c", { listen_channels: ["y"] }),
          ],
          output_edges: [],
        },
      ],
    })
    expect(predictRemoval(linear, "b")).toEqual([["a"], ["c"]])
    expect(predictRemoval(linear, "a")).toEqual([["b", "c"]])
    expect(predictChannelRemoval(linear, channelNodeId("g", "y"))).toEqual([["a", "b"], ["c"]])
  })

  it("keeps a creature with the one that created it, or that takes it over", () => {
    const by = (id, parent) => creature(id, { parent_creature_id: parent })
    const team = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          creatures: [by("top", null), by("mid", "top"), by("low", "mid"), by("leaf", "low")],
        },
      ],
    })
    expect(predictRemoval(team, "leaf")).toEqual([["top", "mid", "low"]])
    expect(predictRemoval(team, "mid")).toEqual([["top", "low", "leaf"]])
    expect(predictRemoval(team, "mid", { subtree: true })).toEqual([["top"]])
    const pair = buildGraphModel({
      graphs: [{ graph_id: "g", creatures: [by("top", null), by("a", "top"), by("b", "top")] }],
    })
    expect(predictRemoval(pair, "top")).toEqual([["a"], ["b"]])
  })

  it("expects no split from an agent outside KT, and no link through it", () => {
    const visited = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          channels: [{ name: "x" }, { name: "y" }],
          creatures: [
            creature("a", { send_channels: ["x"] }),
            creature("b", { listen_channels: ["y"] }),
            creature("claude", { send_channels: ["x", "y"], guest: { waiting: false } }),
          ],
        },
      ],
    })
    expect(predictRemoval(visited, "claude")).toEqual([])
    expect(predictChannelRemoval(visited, channelNodeId("g", "x"))).toEqual([["a"], ["b"]])
  })

  it("hides direct creature channels but still counts them as links for split prediction", () => {
    const direct = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          channels: [{ name: "b", description: "Direct channel to b" }, { name: "x" }],
          creatures: [
            creature("a", { send_channels: ["b", "x"] }),
            creature("b", { listen_channels: ["b"] }),
            creature("c", { listen_channels: ["x"] }),
          ],
        },
      ],
    })
    expect(direct.channels.map((ch) => ch.name)).toEqual(["x"])
    expect(direct.edges.some((e) => e.channelName === "b")).toBe(false)
    expect(direct.creatures.find((c) => c.id === "a").send).toEqual(["x"])
    expect(direct.aliases).toEqual([{ sessionId: "g", name: "b", memberIds: ["a", "b"] }])
    expect(predictChannelRemoval(direct, channelNodeId("g", "x"))).toEqual([["a", "b"], ["c"]])
    const links = direct.edges.filter((e) => e.kind === "direct")
    expect(links).toEqual([
      {
        id: "direct:a:b",
        kind: "direct",
        source: "a",
        target: "b",
        sessionId: "g",
        implicit: false,
      },
    ])
  })

  it("keeps a designed channel that shares a creature's name when the server says it is not direct", () => {
    const named = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          channels: [
            { name: "deploy", description: "deployment planning", direct: false },
            { name: "opus", description: "Direct channel to opus", direct: true },
          ],
          creatures: [
            creature("opus", { listen_channels: ["deploy", "opus"], send_channels: ["deploy"] }),
            creature("deploy", { listen_channels: ["deploy"], send_channels: ["deploy", "opus"] }),
          ],
        },
      ],
    })
    expect(named.channels.map((ch) => ch.name)).toEqual(["deploy"])
    const deploy = named.channels[0]
    expect(deploy.description).toBe("deployment planning")
    expect(deploy.senders.sort()).toEqual(["deploy", "opus"])
    expect(deploy.listeners.sort()).toEqual(["deploy", "opus"])
    expect(named.creatures.find((c) => c.id === "opus").listen).toEqual(["deploy"])
    expect(named.aliases).toEqual([{ sessionId: "g", name: "opus", memberIds: ["opus", "deploy"] }])
    expect(named.edges.filter((e) => e.kind === "direct").map((e) => e.id)).toEqual([
      "direct:deploy:opus",
    ])
    expect(isDirectChannel({ name: "deploy" }, new Set(["deploy"]))).toBe(true)
    expect(isDirectChannel({ name: "deploy", direct: false }, new Set(["deploy"]))).toBe(false)
  })

  it("draws a privileged creature's direct reach to every other member, and nothing it does not have", () => {
    const team = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          channels: [{ name: "w1" }, { name: "w2" }, { name: "boss" }],
          creatures: [
            creature("boss", {
              is_privileged: true,
              listen_channels: ["boss", "w1"],
              send_channels: ["w2"],
            }),
            creature("w1", { listen_channels: ["w1"], send_channels: ["boss"] }),
            creature("w2", { listen_channels: ["w2"] }),
          ],
        },
      ],
    })
    const links = team.edges
      .filter((e) => e.kind === "direct")
      .map((e) => `${e.source}>${e.target}:${e.implicit ? "implicit" : "assigned"}`)
      .sort()
    // boss sends on w2's direct channel, so that link is assigned, not only implied by privilege.
    expect(links).toEqual(["boss>w1:implicit", "boss>w2:assigned", "w1>boss:assigned"])
    expect(team.edges.filter((e) => e.kind === "channel")).toEqual([])
    expect(team.channels).toEqual([])
  })

  it("does not count a privileged creature's direct reach as a link when predicting splits", () => {
    const loose = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          creatures: [
            creature("boss", { is_privileged: true }),
            creature("deputy", { is_privileged: true }),
            creature("a", { send_channels: ["x"] }),
            creature("b", { listen_channels: ["x"] }),
          ],
        },
      ],
    })
    // Reach between two privileged creatures is implied by both, so it is not drawn.
    const links = loose.edges
      .filter((e) => e.kind === "direct")
      .map((e) => `${e.source}>${e.target}`)
    expect(links.sort()).toEqual(["boss>a", "boss>b", "deputy>a", "deputy>b"])
    expect(predictChannelRemoval(loose, channelNodeId("g", "x"))).toEqual([
      ["boss"],
      ["deputy"],
      ["a"],
      ["b"],
    ])
  })

  it("keeps a session whole when an output wire still bridges it", () => {
    const wired = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          creatures: [
            creature("a", { send_channels: ["x"] }),
            creature("b", { listen_channels: ["x"] }),
          ],
          output_edges: [{ edge_id: "e", from: "a", to_creature_id: "b" }],
        },
      ],
    })
    expect(predictChannelRemoval(wired, channelNodeId("g", "x"))).toEqual([["a", "b"]])
  })

  it("draws a wire to a creature on another machine, which is named by its id", () => {
    const across = buildGraphModel({
      graphs: [
        {
          graph_id: "g",
          creatures: [
            { creature_id: "a_1", name: "a", running: true },
            { creature_id: "b_2", name: "b", running: true, home_node: "desk" },
          ],
          output_edges: [{ edge_id: "e", from: "a_1", to: "b_2", to_creature_id: "" }],
        },
      ],
    })
    expect(across.edges).toEqual([expect.objectContaining({ kind: "wire", target: "b_2" })])
  })

  it("tolerates an empty or missing snapshot", () => {
    expect(buildGraphModel(null).creatures).toEqual([])
    expect(buildGraphModel({ graphs: [{ creatures: [creature("x")] }] }).sessions).toEqual([])
  })
})
