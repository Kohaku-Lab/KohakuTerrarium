import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  runtimeGraphAPI: { snapshot: vi.fn(async () => ({ graphs: [] })) },
  sessionAPI: {},
  terrariumAPI: {
    wireCreature: vi.fn(),
    unwireCreature: vi.fn(),
    stopCreature: vi.fn(async () => ({ waiting: [] })),
  },
  wiringAPI: { addOutput: vi.fn(), removeOutput: vi.fn() },
}))

import { useGraphActions } from "@/features/graph/live/useGraphActions"
import { buildGraphModel } from "@/features/graph/model/data/model"
import { terrariumAPI, wiringAPI } from "@/platform/api/api"

import CreatureDetails from "./CreatureDetails.vue"
import EdgeDetails from "./EdgeDetails.vue"

const WAITS = "can be changed once desk is back"
const AWAY = { away_since: 1700000000 }

/** A team of `near` here and `far` on desk, with what the page needs of a view. */
function viewOf({ away }) {
  const creature = (creature_id, home_node, extra = {}) => ({
    creature_id,
    name: creature_id,
    home_node,
    running: true,
    send_channels: ["docs"],
    ...extra,
  })
  const model = buildGraphModel({
    graphs: [
      {
        graph_id: "g",
        channels: [{ name: "docs" }, { name: "plan" }],
        creatures: [creature("near", "_host"), creature("far", "desk", away ? AWAY : {})],
        output_edges: [{ edge_id: "w", from: "near", to_creature_id: "far" }],
      },
    ],
  })
  const index = new Map()
  for (const item of model.creatures) index.set(item.id, { kind: "creature", item })
  for (const item of model.channels) index.set(item.id, { kind: "channel", item })
  for (const item of model.edges) index.set(item.id, { kind: "edge", item })
  return { isSample: false, model, index, projection: { groups: [] }, select: vi.fn() }
}

function open(component, view, props) {
  const global = { stubs: { CreatureModelPicker: true, SiteChip: true, SpawnLimits: true } }
  return mount(component, { props: { view, actions: useGraphActions(view), ...props }, global })
}

async function pressAll(wrapper, selector) {
  for (const button of wrapper.findAll(selector)) await button.trigger("click")
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

it("offers a stop but no channel switch while the machine of a creature is away", async () => {
  const far = (view) => ({ creature: view.model.creatures.find((c) => c.id === "far") })
  let view = viewOf({ away: true })
  let details = open(CreatureDetails, view, far(view))
  expect(details.text()).toContain(WAITS)
  await pressAll(details, ".kt-graph-toggle")
  expect(terrariumAPI.wireCreature).not.toHaveBeenCalled()
  expect(terrariumAPI.unwireCreature).not.toHaveBeenCalled()
  await details.find(".i-carbon-pause").trigger("click")
  expect(terrariumAPI.stopCreature).toHaveBeenCalledWith("g", "far")

  view = viewOf({ away: false })
  details = open(CreatureDetails, view, far(view))
  expect(details.text()).not.toContain(WAITS)
  await pressAll(details, ".kt-graph-toggle")
  expect(terrariumAPI.unwireCreature.mock.calls).toEqual([["g", "far", "docs", "send"]])
  expect(terrariumAPI.wireCreature.mock.calls).toEqual([
    ["g", "far", "docs", "listen"],
    ["g", "far", "plan", "send"],
    ["g", "far", "plan", "listen"],
  ])
})

it("keeps a line of a creature that is away as it is, but takes a wire to it off", async () => {
  const view = viewOf({ away: true })
  const line = (kind, source) => ({
    edge: view.model.edges.find((e) => e.kind === kind && e.source === source),
  })
  const membership = open(EdgeDetails, view, line("channel", "far"))
  expect(membership.text()).toContain(WAITS)
  await pressAll(membership, ".kt-graph-toggle, .kt-graph-action")
  expect(terrariumAPI.unwireCreature).not.toHaveBeenCalled()

  expect(open(EdgeDetails, view, line("channel", "near")).text()).not.toContain(WAITS)

  // To change a wire is to make it anew, which would lose it here.
  const wire = open(EdgeDetails, view, line("wire", "near"))
  expect(wire.text()).toContain(WAITS)
  await wire.find("textarea").setValue("look at this")
  await pressAll(wire, "button:not(.kt-graph-action--danger)")
  expect(wiringAPI.removeOutput).not.toHaveBeenCalled()
  await pressAll(wire, ".kt-graph-action--danger")
  expect(wiringAPI.removeOutput).toHaveBeenCalledWith("g", "near", "w")
  expect(wiringAPI.addOutput).not.toHaveBeenCalled()
})
