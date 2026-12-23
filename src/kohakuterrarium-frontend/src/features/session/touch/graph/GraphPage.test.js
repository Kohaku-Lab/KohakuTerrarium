import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))
vi.mock("@/platform/api/api", () => ({
  default: { get: vi.fn() },
  runtimeGraphAPI: { snapshot: vi.fn(async () => TEAM) },
  terrariumAPI: {
    wireCreature: vi.fn(),
    unwireCreature: vi.fn(),
    removeChannel: vi.fn(),
    updateChannel: vi.fn(),
  },
  wiringAPI: { addOutput: vi.fn(), removeOutput: vi.fn() },
  sessionAPI: { removeCreature: vi.fn(), setSpawnBudget: vi.fn() },
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() },
}))

import GraphPage from "./GraphPage.vue"
import LinksSheet from "./LinksSheet.vue"
import { mountInSession } from "@/features/session/testing/phoneHost"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { sessionAPI, terrariumAPI, wiringAPI } from "@/platform/api/api"
import { channelNodeId } from "@/features/graph/model/data/model"

const creature = (name, extra = {}) => ({
  creature_id: name,
  name,
  running: true,
  listen_channels: [],
  send_channels: [],
  ...extra,
})
const team = (...creatures) => ({
  graphs: [
    {
      graph_id: "g1",
      name: "team",
      channels: [{ name: "tasks" }],
      creatures,
      output_edges: [{ edge_id: "e1", from: "worker", to_creature_id: "tester" }],
    },
  ],
})
const TEAM = team(
  creature("worker", { send_channels: ["tasks"] }),
  creature("lead", { is_privileged: true, listen_channels: ["tasks"] }),
  creature("tester", { is_processing: true }),
)

function open(component, props = {}, snapshot = TEAM) {
  const live = useGraphLiveStore()
  vi.spyOn(live, "acquire").mockImplementation(() => {})
  vi.spyOn(live, "release").mockImplementation(() => {})
  live.snapshot = snapshot
  return mountInSession(component, { props })
}
const at = (wrapper, id) => wrapper.find(`[data-test='${id}']`)

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe("GraphPage", () => {
  it("draws the session, tells what the tapped creature is, and opens its chat", async () => {
    const { wrapper, ctx, chat } = open(GraphPage)
    expect(wrapper.findAll("[data-test^='graph-creature-']").map((c) => c.text())).toEqual([
      "lead",
      "worker",
      "tester",
    ])
    expect(at(wrapper, "graph-legend").exists()).toBe(true)

    await at(wrapper, "graph-creature-worker").trigger("click")
    expect(at(wrapper, "graph-picked").text()).toContain("worker")
    expect(at(wrapper, "graph-creature-lead").classes()).not.toContain("opacity-35")

    ctx.setTab("graph")
    await at(wrapper, "graph-chat").trigger("click")
    expect(chat.activeTab).toBe("worker")
    expect(ctx.tab.value).toBe("chat")
  })

  it("says the same in words, and a line there opens the channel's connections", async () => {
    const { wrapper, ctx } = open(GraphPage)
    await at(wrapper, "graph-view-list").trigger("click")
    const line = at(wrapper, "graph-word-tasks")
    expect(line.text()).toMatch(/Sends: worker.*Listens: lead/s)
    expect(at(wrapper, "graph-words").text()).toContain("worker → tester")
    await line.trigger("click")
    expect(ctx.sheet.value).toMatchObject({
      kind: "links",
      payload: { kind: "channel", id: channelNodeId("g1", "tasks") },
    })
  })
})

describe("LinksSheet", () => {
  it("asks what happens to the creatures below before it takes one out", async () => {
    const below = team(
      creature("lead", { is_privileged: true }),
      creature("worker", { parent_creature_id: "lead" }),
      creature("tester", { parent_creature_id: "worker" }),
    )
    const { wrapper } = open(LinksSheet, { kind: "creature", id: "worker" }, below)
    expect(at(wrapper, "links-maker").text()).toBe("Created by lead")
    await at(wrapper, "links-remove").trigger("click")
    expect(at(wrapper, "links-remove").exists()).toBe(false)
    expect(at(wrapper, "links-remove-keep").text()).toContain("lead takes it over")
    await at(wrapper, "links-remove-subtree").trigger("click")
    await flushPromises()
    expect(sessionAPI.removeCreature).toHaveBeenCalledWith("g1", "worker", { subtree: true })
  })

  it("closes a channel and opens it again", async () => {
    const id = channelNodeId("g1", "tasks")
    const { wrapper } = open(LinksSheet, { kind: "channel", id })
    expect(at(wrapper, "links-closed").attributes("aria-checked")).toBe("false")
    await at(wrapper, "links-closed").trigger("click")
    await flushPromises()
    expect(terrariumAPI.updateChannel).toHaveBeenCalledWith("g1", "tasks", { closed: true })
  })

  it("joins and leaves a channel one way at a time, and turns an output wire off", async () => {
    const { wrapper } = open(LinksSheet, { kind: "creature", id: "worker" })
    expect(at(wrapper, "links-send-tasks").attributes("aria-pressed")).toBe("true")
    await at(wrapper, "links-listen-tasks").trigger("click")
    await flushPromises()
    expect(terrariumAPI.wireCreature).toHaveBeenCalledWith("g1", "worker", "tasks", "listen")
    await at(wrapper, "links-send-tasks").trigger("click")
    await flushPromises()
    expect(terrariumAPI.unwireCreature).toHaveBeenCalledWith("g1", "worker", "tasks", "send")
    await at(wrapper, "links-wire-tester").trigger("click")
    await flushPromises()
    expect(wiringAPI.removeOutput).toHaveBeenCalledWith("g1", "worker", "e1")
  })

  it("says beside a creature whose machine is away that its connections have to wait", async () => {
    const words = "can be changed once desk is back"
    const away = { home_node: "desk", away_since: 1700000000 }
    const snapshot = team(
      creature("worker", { send_channels: ["tasks"] }),
      creature("tester", { listen_channels: ["tasks"], ...away }),
    )
    const channel = open(
      LinksSheet,
      { kind: "channel", id: channelNodeId("g1", "tasks") },
      snapshot,
    ).wrapper
    expect(channel.text().split(words)).toHaveLength(2)
    expect(at(channel, "links-listen-tester").attributes("disabled")).toBeDefined()
    await at(channel, "links-listen-worker").trigger("click")
    expect(terrariumAPI.wireCreature).toHaveBeenCalledWith("g1", "worker", "tasks", "listen")

    const tester = open(LinksSheet, { kind: "creature", id: "tester" }, snapshot).wrapper
    expect(tester.text().split(words)).toHaveLength(2)
    expect(at(tester, "links-listen-tasks").attributes("disabled")).toBeDefined()
    expect(at(tester, "links-wire-worker").attributes("disabled")).toBeDefined()

    // The wire it has to the one that is away can be taken off, and not be made again.
    const worker = open(LinksSheet, { kind: "creature", id: "worker" }, snapshot).wrapper
    expect(worker.text()).not.toContain(words)
    await at(worker, "links-wire-tester").trigger("click")
    expect(wiringAPI.removeOutput).toHaveBeenCalledWith("g1", "worker", "e1")
  })

  it("takes a creature out on the second tap only, and never the last one", async () => {
    const { wrapper } = open(LinksSheet, { kind: "creature", id: "worker" })
    await at(wrapper, "links-remove").trigger("click")
    expect(sessionAPI.removeCreature).not.toHaveBeenCalled()
    await at(wrapper, "links-remove").trigger("click")
    await flushPromises()
    expect(sessionAPI.removeCreature).toHaveBeenCalledWith("g1", "worker", {})

    setActivePinia(createPinia())
    const alone = open(LinksSheet, { kind: "creature", id: "solo" }, team(creature("solo")))
    expect(at(alone.wrapper, "links-send-tasks").exists()).toBe(true)
    expect(at(alone.wrapper, "links-remove").exists()).toBe(false)
  })
})
