// @vitest-environment node
import { describe, expect, it, vi } from "vitest"

import { buildGraphModel, channelNodeId, indexModel } from "@/features/graph/model/data/model"

import { deleteRequestForSelection } from "./deleteRequests"

const t = (key, params) => (params ? `${key}:${JSON.stringify(params)}` : key)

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

const model = buildGraphModel({
  graphs: [
    {
      graph_id: "g",
      name: "team",
      creatures: [
        creature("a", { send_channels: ["x"], is_privileged: true }),
        creature("b", { listen_channels: ["x"], send_channels: ["y"], is_processing: true }),
        creature("c", { listen_channels: ["y"] }),
      ],
      output_edges: [{ edge_id: "w", from: "a", to_creature_id: "c" }],
    },
  ],
})

function viewWith(selected) {
  return { model, index: indexModel(model), selected }
}

function actionsMock() {
  return {
    removeCreature: vi.fn(),
    removeChannel: vi.fn(),
    removeEdge: vi.fn(),
    stopSession: vi.fn(),
  }
}

describe("delete requests", () => {
  it("warns about an interrupted turn and the predicted split before removing a creature", async () => {
    const actions = actionsMock()
    const b = model.creatures.find((c) => c.id === "b")
    const req = deleteRequestForSelection(viewWith({ kind: "creature", item: b }), actions, t)
    expect(req.lines).toContain("graph.confirm.interruptsTurn")
    expect(req.lines.some((l) => l.startsWith("graph.confirm.splits"))).toBe(false)
    await req.run()
    expect(actions.removeCreature).toHaveBeenCalledWith(b)
  })

  it("asks what happens to the creatures below, and tells what each answer splits", async () => {
    const line = (id, parent, extra) => creature(id, { parent_creature_id: parent, ...extra })
    const tree = buildGraphModel({
      graphs: [
        {
          graph_id: "t",
          creatures: [
            line("top", null, { send_channels: ["x"] }),
            line("mid", "top", { listen_channels: ["x"], send_channels: ["y"] }),
            line("low", "mid", {
              listen_channels: ["y"],
              send_channels: ["z"],
              home_node: "desk",
              away_since: 1000,
            }),
            line("leaf", "low", { listen_channels: ["z"] }),
          ],
        },
      ],
    })
    const actions = actionsMock()
    const ask = (id) => {
      const item = tree.creatures.find((c) => c.id === id)
      const view = { model: tree, index: indexModel(tree), selected: { kind: "creature", item } }
      return { item, req: deleteRequestForSelection(view, actions, t) }
    }
    const { item: mid, req } = ask("mid")
    const [keep, subtree] = req.choices
    expect(keep.label).toBe('graph.team.keepFor:{"n":1,"name":"top"}')
    expect(keep.lines).toEqual([])
    expect(subtree.label).toBe('graph.team.removeAll:{"n":2}')
    expect(subtree.lines).toEqual([
      "· low, leaf",
      'machine.removedLater:{"names":"low","machine":"desk"}',
    ])
    expect(req.lines).toHaveLength(1)
    expect(ask("low").req.lines).toContain('machine.removedLater:{"names":"low","machine":"desk"}')
    await keep.run()
    expect(actions.removeCreature).toHaveBeenLastCalledWith(mid)
    await subtree.run()
    expect(actions.removeCreature).toHaveBeenLastCalledWith(mid, { subtree: true })

    expect(ask("top").req.choices[0].label).toBe('graph.team.keep:{"n":1}')
    expect(ask("top").req.choices[1].lines[1]).toBe(
      'machine.removedLater:{"names":"low","machine":"desk"}',
    )
    expect(ask("leaf").req.choices).toBeUndefined()
  })

  it("lists the components when removing a channel would split the session", () => {
    const pair = buildGraphModel({
      graphs: [
        {
          graph_id: "p",
          creatures: [
            creature("left", { send_channels: ["x"] }),
            creature("right", { listen_channels: ["x"] }),
          ],
        },
      ],
    })
    const channel = pair.channels[0]
    const view = {
      model: pair,
      index: indexModel(pair),
      selected: { kind: "channel", item: channel },
    }
    const req = deleteRequestForSelection(view, actionsMock(), t)
    expect(req.lines).toContain('graph.confirm.splits:{"n":2}')
    expect(req.lines).toContain("· right")
  })

  it("does not warn about a split when an output wire keeps the session connected", () => {
    const channel = model.channels.find((ch) => ch.id === channelNodeId("g", "x"))
    const req = deleteRequestForSelection(
      viewWith({ kind: "channel", item: channel }),
      actionsMock(),
      t,
    )
    expect(req.lines.some((l) => l.startsWith("graph.confirm.splits"))).toBe(false)
  })

  it("stops a session in which nobody works at once", () => {
    const actions = actionsMock()
    const graphs = [{ graph_id: "quiet", creatures: [creature("a"), creature("b")] }]
    const resting = buildGraphModel({ graphs })
    const selected = { kind: "group", item: { kind: "session", key: "quiet" } }
    const view = { model: resting, index: indexModel(resting), selected }
    expect(deleteRequestForSelection(view, actions, t)).toBeNull()
    expect(actions.stopSession).toHaveBeenCalledExactlyOnceWith("quiet")
  })

  it("asks before stopping a whole session in which a creature works", async () => {
    const actions = actionsMock()
    const req = deleteRequestForSelection(
      viewWith({ kind: "group", item: { kind: "session", key: "g" } }),
      actions,
      t,
    )
    expect(actions.stopSession).not.toHaveBeenCalled()
    await req.run()
    expect(actions.stopSession).toHaveBeenCalledWith("g")
    expect(
      deleteRequestForSelection(
        viewWith({ kind: "group", item: { kind: "host", key: "_host" } }),
        actions,
        t,
      ),
    ).toBeNull()
  })
})
