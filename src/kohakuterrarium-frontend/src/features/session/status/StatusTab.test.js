import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  sessionAPI: { getEvents: vi.fn() },
  terrariumAPI: { stopCreature: vi.fn(), startCreature: vi.fn() },
}))
vi.mock("@/platform/clipboard/clipboard", () => ({ copyText: vi.fn(async () => {}) }))

import AgentsTable from "./AgentsTable.vue"
import ChannelsTable from "./ChannelsTable.vue"
import CompactionsTable from "./CompactionsTable.vue"
import DrivesTable from "./DrivesTable.vue"
import JobsTable from "./JobsTable.vue"
import SessionCard from "./SessionCard.vue"
import UsageCard from "./UsageCard.vue"
import { drivesAPI } from "@/features/drives/store/drivesApi"
import { mountInSession, PHONE_INSTANCE, phoneChat } from "@/features/session/testing/phoneHost"
import PhoneAgentSheet from "@/features/session/phone/PhoneAgentSheet.vue"
import { sessionAPI, terrariumAPI } from "@/platform/api/api"
import { copyText } from "@/platform/clipboard/clipboard"

const SESSION = {
  sessionInfo: { sessionId: "team_42" },
  messagesByTab: {},
  _rootSourceName: "lead",
}
const done = (id, ts, extra = {}) => ({
  type: "compact_complete",
  event_id: id,
  ts,
  round: 1,
  messages_compacted: 12,
  summary: `Summary ${id}`,
  ...extra,
})

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  localStorage.clear()
})

describe("compactions", () => {
  it("lists those of every creature from the saved session, newest first, and again after the next one", async () => {
    const pages = {
      lead: [
        { events: [done(3, 100)], next_cursor: 3 },
        { events: [done(9, 300, { type: "compact_skipped", summary: "", reason: "too short" })] },
      ],
      worker: [{ events: [done(5, 200, { because: "idle" })] }],
    }
    sessionAPI.getEvents.mockImplementation(async (_name, { agent, cursor }) =>
      cursor ? pages[agent][1] : pages[agent][0],
    )
    const chat = phoneChat(SESSION)
    const { wrapper, ctx } = mountInSession(CompactionsTable, { chat, tab: "status" })
    await flushPromises()
    expect(sessionAPI.getEvents.mock.calls.map(([name]) => name)).toEqual(Array(3).fill("team_42"))
    const rows = () => wrapper.findAll("[data-test='status-compaction']").map((r) => r.text())
    expect(rows()).toHaveLength(3)
    expect(rows()[0]).toMatch(/^lead.*skipped.*too short$/)
    expect(rows()[1]).toMatch(/^worker.*12 messages.*while you were away.*Summary 5$/)
    expect(rows()[2]).toMatch(/Summary 3$/)

    sessionAPI.getEvents.mockClear()
    chat.messagesByTab = { worker: [{ role: "compact", status: "running" }] }
    await flushPromises()
    expect(sessionAPI.getEvents).not.toHaveBeenCalled()
    chat.messagesByTab.worker[0].status = "done"
    await flushPromises()
    expect(sessionAPI.getEvents).toHaveBeenCalled()

    ctx.setTab("chat")
    sessionAPI.getEvents.mockClear()
    chat.messagesByTab.worker.push({ role: "compact", status: "done" })
    await flushPromises()
    expect(sessionAPI.getEvents).not.toHaveBeenCalled()
  })

  it("shows the others when one creature has nothing saved, and says a real failure", async () => {
    sessionAPI.getEvents.mockImplementation(async (_name, { agent }) => {
      if (agent === "lead") throw { response: { status: 404, data: { detail: "no agent" } } }
      return { events: [done(5, 200)] }
    })
    const open = async () => {
      const { wrapper } = mountInSession(CompactionsTable, {
        chat: phoneChat(SESSION),
        tab: "status",
      })
      await flushPromises()
      return wrapper
    }
    let wrapper = await open()
    expect(wrapper.findAll("[data-test='status-compaction']")).toHaveLength(1)
    expect(wrapper.find("[role='alert']").exists()).toBe(false)

    sessionAPI.getEvents.mockRejectedValue(new Error("disk gone"))
    wrapper = await open()
    expect(wrapper.get("[role='alert']").text()).toContain("disk gone")
  })
})

it("shows a creature whose machine is away since when, and stops it or takes that back", async () => {
  const noon = new Date()
  noon.setHours(12, 5, 0, 0)
  const far = {
    name: "far",
    creature_id: "far_1",
    running: true,
    status: "away",
    home_node: "desk",
  }
  const open = async (more) => {
    const instance = { ...PHONE_INSTANCE, creatures: [{ ...far, ...more }] }
    const stubs = {
      AppSheet: { template: "<div><slot name='title' /><slot /><slot name='footer' /></div>" },
    }
    const { wrapper } = mountInSession(PhoneAgentSheet, { props: { name: "far" }, instance, stubs })
    await flushPromises()
    return wrapper
  }
  terrariumAPI.stopCreature.mockResolvedValue({ waiting: [{ name: "far", machine: "desk" }] })
  const w = await open({ awaySince: noon.getTime(), held: "" })
  expect(w.get("[data-test='phone-agent-state']").text()).toMatch(/^away since 12:05/)
  await w.get("[data-test='phone-agent-stop']").trigger("click")
  expect(terrariumAPI.stopCreature).toHaveBeenCalledWith("g1", "far")

  const held = await open({ awaySince: noon.getTime(), held: "stop" })
  expect(held.get("[data-test='phone-agent-state']").text()).toMatch(/stops once it is back$/)
  await held.get("[data-test='phone-agent-start']").trigger("click")
  expect(terrariumAPI.startCreature).toHaveBeenCalledWith("g1", "far")
})

it("copies the id the session is saved under", async () => {
  const { wrapper } = mountInSession(SessionCard, { chat: phoneChat(SESSION), tab: "status" })
  await wrapper.get("[data-test='status-copy-id']").trigger("click")
  await flushPromises()
  expect(copyText).toHaveBeenCalledWith("team_42")
  expect(wrapper.get("[data-test='status-copy-id']").attributes("title")).toBe("Copied")
})

describe("cards while the session loads", () => {
  it("show neither a number nor that there is nothing", async () => {
    const instance = { id: "g1", creatures: [], creature_count: 3, channels: [] }
    for (const [table, id] of [
      [AgentsTable, "agents"],
      [ChannelsTable, "channels"],
      [CompactionsTable, "compactions"],
      [JobsTable, "jobs"],
    ]) {
      const { wrapper } = mountInSession(table, { instance, tab: "status" })
      expect(wrapper.find(`[data-test='status-loading-${id}']`).text()).toMatch(/Loading\.\.\.$/)
      expect(wrapper.text()).not.toMatch(/0|No /)
      const empty = mountInSession(table, { instance: { id: "g1", creatures: [] }, tab: "status" })
      await flushPromises()
      expect(empty.wrapper.find(`[data-test='status-empty-${id}']`).exists()).toBe(true)
    }
    const { wrapper } = mountInSession(UsageCard, { instance, tab: "status" })
    expect(wrapper.text()).not.toMatch(/0/)
  })
})

describe("drives", () => {
  it("shows the open ones of a long list first, a page at a time, and opens one by its title", async () => {
    const drive = (i, status) => ({
      drive_id: `d${i}`,
      title: `Drive ${i}`,
      revision: 1,
      kind: "goal",
      status,
    })
    const ended = Array.from({ length: 48 }, (_, i) => drive(i, "completed"))
    vi.spyOn(drivesAPI, "list").mockResolvedValue([
      ...ended,
      drive(48, "paused"),
      drive(49, "active"),
    ])
    const { wrapper, ctx } = mountInSession(DrivesTable, { chat: phoneChat(SESSION) })
    await flushPromises()
    const titles = () => wrapper.findAll("tbody td:first-child").map((cell) => cell.text())
    expect(titles().slice(0, 3)).toEqual(["Drive 49", "Drive 48", "Drive 0"])
    expect(titles()).toHaveLength(20)
    const more = () => wrapper.find("[data-test='status-drives-more']")
    await more().trigger("click")
    expect(titles()).toHaveLength(40)
    await more().trigger("click")
    expect(titles()).toHaveLength(50)
    expect(more().exists()).toBe(false)

    await wrapper.find("[data-test='status-drive-d48'] button").trigger("click")
    expect(ctx.side.value).toMatchObject({ kind: "drive", payload: { driveId: "d48" } })
  })
})
