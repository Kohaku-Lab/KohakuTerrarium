import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  sessionAPI: { getEvents: vi.fn() },
}))
vi.mock("@/platform/clipboard/clipboardMedia", () => ({ copyText: vi.fn(async () => {}) }))

import AgentsTable from "./AgentsTable.vue"
import ChannelsTable from "./ChannelsTable.vue"
import CompactionsTable from "./CompactionsTable.vue"
import JobsTable from "./JobsTable.vue"
import SessionCard from "./SessionCard.vue"
import UsageCard from "./UsageCard.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { sessionAPI } from "@/platform/api/api"
import { copyText } from "@/platform/clipboard/clipboardMedia"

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
      worker: [{ events: [done(5, 200)] }],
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
    expect(rows()[1]).toMatch(/^worker.*12 messages.*Summary 5$/)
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
