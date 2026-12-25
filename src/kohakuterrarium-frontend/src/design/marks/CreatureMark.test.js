/** Every desktop place that names a creature marks it the same: at work, idle or stopped. */

import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/device/useDensity", async () => {
  const { ref } = await import("vue")
  return { useDensity: () => ({ isCompact: ref(false) }) }
})
vi.mock("@/platform/api/api", () => ({
  configAPI: { getModels: vi.fn(async () => []) },
  terrariumAPI: {},
}))

import SessionBar from "@/features/session/bar/SessionBar.vue"
import MembersPanel from "@/features/session/room/members/MembersPanel.vue"
import ConversationRail from "@/features/session/chat/columns/ConversationRail.vue"
import ConversationStrip from "@/features/session/chat/ConversationStrip.vue"
import AgentsWidget from "@/features/session/dock/widgets/AgentsWidget.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import AgentsTable from "@/features/session/status/AgentsTable.vue"

const instance = {
  id: "g1",
  graph_id: "g1",
  status: "running",
  creatures: [
    { name: "writer", listen_channels: ["tasks"] },
    { name: "idler", listen_channels: ["tasks"] },
    { name: "halted", running: false, listen_channels: ["tasks"] },
    { name: "runner", listen_channels: ["tasks"] },
  ],
  channels: [{ name: "tasks" }],
}
const PLACES = {
  ConversationRail: [ConversationRail, (n) => `[data-test="switch-${n}"]`],
  ConversationStrip: [ConversationStrip, (n) => `[data-test="switch-${n}"]`],
  MembersPanel: [MembersPanel, (n) => `[data-test="member-${n}"]`],
  AgentsWidget: [AgentsWidget],
  AgentsTable: [AgentsTable, (n) => `[data-test="status-agent-${n}"]`],
}

function rowOf(wrapper, name, place) {
  if (place !== "AgentsWidget") return wrapper.get(PLACES[place][1](name)).element
  return wrapper.get(`[data-test="v2-agent-chat-${name}"]`).element.closest(".group")
}

function markOf(row) {
  if (row.querySelector(".i-carbon-circle-dash")) return "at work"
  if (row.querySelector(".rounded-full.bg-aquamarine")) return "green dot"
  if (row.querySelector(".rounded-full.border-aquamarine")) return "idle"
  if (row.querySelector(".rounded-full.bg-warm-400")) return "stopped"
  return "none"
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

describe("the mark of a creature", () => {
  it.each(Object.keys(PLACES))("%s", (place) => {
    const chat = phoneChat({
      _rootSourceName: null,
      activeTab: "ch:tasks",
      unreadCounts: {},
      processingByTab: { writer: true, idler: false },
      runningJobs: { j1: { name: "bash", tab: "runner" } },
    })
    const { wrapper } = mountInSession(PLACES[place][0], {
      instance,
      chat,
      props: { channel: "tasks" },
    })
    const marks = Object.fromEntries(
      instance.creatures.map((c) => [c.name, markOf(rowOf(wrapper, c.name, place))]),
    )
    expect(marks).toEqual({
      writer: "at work",
      idler: "idle",
      halted: "stopped",
      runner: "at work",
    })
  })
})

describe("the mark of a session", () => {
  const cases = [
    ["idle", {}, { status: "running" }],
    ["at work", { processingByTab: { writer: true } }, { status: "running" }],
    ["at work", { runningJobs: { j1: { name: "bash", tab: "runner" } } }, { status: "running" }],
    ["stopped", {}, { status: "stopped" }],
  ]
  it.each(cases)("is %s with %j", (mark, work, state) => {
    const chat = phoneChat({ processingByTab: { idler: false }, runningJobs: {}, ...work })
    const { wrapper } = mountInSession(SessionBar, { instance: { ...instance, ...state }, chat })
    expect(markOf(wrapper.element)).toBe(mark)
  })
})
