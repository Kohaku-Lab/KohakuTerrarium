import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { ref } from "vue"

import SessionHistoryViewer from "@/features/history/viewer/SessionHistoryViewer.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { sessionAPI } from "@/platform/api/api"

const compact = ref(true)
vi.mock("@/platform/device/useDensity", () => ({ useDensity: () => ({ isCompact: compact }) }))

const page = (messages) => ({
  messages,
  events: [],
  history_page: {
    version: 1,
    stream: "snapshot",
    history_id: "h1",
    before: "s1",
    after: "s9",
    has_older: false,
    has_newer: false,
    reset_required: false,
  },
  live_job_ids: [],
})
const said = (who) => [
  { role: "user", content: `asked ${who}`, _history_key: "s1" },
  { role: "assistant", content: `answer of ${who}`, _history_key: "s2" },
]
// As a session with recorded events gives them: only these rows have actions.
const withParts = (who) => [
  { id: "u1", role: "user", content: `asked ${who}` },
  { id: "a1", role: "assistant", parts: [{ type: "text", content: `answer of ${who}` }] },
]

let wrapper
let pages
async function read(targets, messages = (_, target) => said(target)) {
  const pinia = createPinia()
  setActivePinia(pinia)
  useSessionDetailStore().name = "team"
  vi.spyOn(sessionAPI, "getHistoryIndex").mockResolvedValue({ meta: {}, targets })
  pages = vi
    .spyOn(sessionAPI, "getHistoryPage")
    .mockImplementation(async (...args) => page(messages(...args)))
  wrapper = mount(SessionHistoryViewer, { attachTo: document.body, global: { plugins: [pinia] } })
  await flushPromises()
  return useChatStore("session:team")
}
beforeEach(() => localStorage.clear())
afterEach(() => {
  compact.value = true
  wrapper?.unmount()
  vi.restoreAllMocks()
})

it("draws the chat of the phone: messages, a tab for each creature and channel, and only copying", async () => {
  const chat = await read(["lead", "coder", "ch:tasks"])
  const tabs = () => wrapper.findAll("[role='tab']")
  expect(tabs().map((tab) => tab.text())).toEqual(["Stoppedlead", "Stoppedcoder", "#tasks"])
  expect(wrapper.text()).toContain("asked lead")
  expect(wrapper.text()).toContain("answer of lead")
  chat.messagesByTab.lead = withParts("lead")
  await flushPromises()
  const actions = wrapper.findAll(".msg-action-btn").map((b) => b.attributes("aria-label"))
  expect(actions).toHaveLength(2)
  expect(actions.every((label) => label.startsWith("Copy"))).toBe(true)
  await tabs()[1].trigger("click")
  await flushPromises()
  expect(tabs().map((tab) => tab.attributes("aria-selected"))).toEqual(["false", "true", "false"])
  expect(wrapper.text()).toContain("answer of coder")
  expect(wrapper.text()).not.toContain("answer of lead")
  await tabs()[0].trigger("click")
  await flushPromises()
  expect(wrapper.text()).toContain("answer of lead")
  expect(pages).toHaveBeenCalledTimes(2)
})

it("has no strip for a lone creature, and says when nothing was said", async () => {
  await read(["lead"])
  expect(wrapper.find("[data-test='reading-strip']").exists()).toBe(false)
  wrapper.unmount()
  await read(["lead"], () => [])
  expect(wrapper.find("[data-test='reading-chat']").text()).toBe("No saved messages")
})

it("shows a question nobody answered without a way to answer it", async () => {
  const chat = await read(["lead"])
  chat.messagesByTab.lead = [
    {
      id: "q1",
      role: "ui_event",
      uiEventType: "confirm",
      interactive: true,
      eventId: "q1",
      payload: { prompt: "Go on?", options: [{ id: "yes", label: "Yes" }] },
    },
  ]
  await flushPromises()
  const question = wrapper.get("[data-test='reading-unanswered']")
  expect(question.text()).toContain("Go on?")
  expect(question.text()).toContain("Not answered")
  expect(question.get("[inert]").text()).toContain("Yes")
})

it("offers no second answer on the desktop either", async () => {
  compact.value = false
  const chat = await read(["lead"])
  chat.messagesByTab.lead = withParts("lead")
  await flushPromises()
  expect(wrapper.find("[data-test='reading-chat']").exists()).toBe(false)
  expect(wrapper.text()).toContain("answer of lead")
  expect(wrapper.findAll(".msg-action-btn")).toHaveLength(2)
})
