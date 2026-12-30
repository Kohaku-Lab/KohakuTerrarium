import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { ref } from "vue"

import SessionDetail from "@/features/history/viewer/SessionDetail.vue"
import SessionHistoryViewer from "@/features/history/viewer/SessionHistoryViewer.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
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
async function read(targets, messages = (_, target) => said(target), meta = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  useSessionDetailStore().name = "team"
  vi.spyOn(sessionAPI, "getHistoryIndex").mockResolvedValue({ meta, targets })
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
  delete Element.prototype.scrollIntoView
  delete Element.prototype.animate
  delete Range.prototype.getBoundingClientRect
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

async function pointAtRows() {
  for (const row of wrapper.findAll(".kt-conversation-row")) await row.trigger("pointerenter")
}

it("draws the chat of the phone: messages, a tab for each creature and channel, and only copying", async () => {
  const chat = await read(["lead", "coder", "ch:tasks"])
  const tabs = () => wrapper.findAll("[role='tab']")
  expect(tabs().map((tab) => tab.text())).toEqual(["lead", "coder", "#tasks"])
  expect(wrapper.text()).toContain("asked lead")
  expect(wrapper.text()).toContain("answer of lead")
  chat.messagesByTab.lead = withParts("lead")
  await flushPromises()
  await pointAtRows()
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
  expect(wrapper.find("[data-test='saved-strip']").exists()).toBe(false)
  wrapper.unmount()
  await read(["lead"], () => [])
  expect(wrapper.find("[data-test='saved-conversation']").text()).toContain("No saved messages")
})

it.each([true, false])("shows a question nobody answered as such (phone: %s)", async (phone) => {
  compact.value = phone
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
  const question = wrapper.get("[data-test='saved-unanswered']")
  expect(question.text()).toContain("Go on?")
  expect(question.text()).toContain("Not answered")
  expect(question.get("[inert]").text()).toContain("Yes")
})

it.each([
  ["phone", true],
  ["desktop", false],
])("opens at the place that Find named, reading back for it (%s)", async (_, isCompact) => {
  compact.value = isCompact
  const shown = []
  vi.stubGlobal("CSS", { escape: (text) => text.replace(/[^\w-]/g, "\\$&") })
  Range.prototype.getBoundingClientRect = () => new DOMRect()
  Element.prototype.scrollIntoView = function () {
    shown.push(this.textContent || this.nextElementSibling?.textContent)
  }
  const pinia = createPinia()
  setActivePinia(pinia)
  useSessionDetailStore().name = "team"
  const index = { meta: {}, targets: ["lead", "coder"] }
  vi.spyOn(sessionAPI, "getHistoryIndex").mockResolvedValue(index)
  const row = (n) => ({ role: "user", content: `question ${n}`, _history_key: `s${n}` })
  const from = (start, older) => {
    const at = page([start, start + 1].map(row))
    Object.assign(at.history_page, {
      before: `s${start}`,
      after: `s${start + 1}`,
      has_older: older,
    })
    return at
  }
  vi.spyOn(sessionAPI, "getHistoryPage").mockImplementation(
    async (_name, _tab, { before }) =>
      ({ s5: from(3, true), s3: from(1, false) })[before] || from(5, true),
  )
  const chat = useChatStore("session:team")
  chat.landing = { tab: "coder", said: { turn: null, text: "question 2", words: ["question"] } }
  wrapper = mount(SessionHistoryViewer, { attachTo: document.body, global: { plugins: [pinia] } })
  await vi.waitFor(() => expect(shown.at(-1)).toContain("question 2"))
  expect(chat.activeTab).toBe("coder")
  expect(chat.landing).toBeNull()
})

it("offers no second answer on the desktop either", async () => {
  compact.value = false
  const chat = await read(["lead"])
  chat.messagesByTab.lead = withParts("lead")
  await flushPromises()
  expect(wrapper.text()).toContain("answer of lead")
  await pointAtRows()
  expect(wrapper.findAll(".msg-action-btn")).toHaveLength(2)
})

it.each([
  ["phone", true],
  ["desktop", false],
])("keeps what was read back while another tab is shown (%s)", async (_, isCompact) => {
  compact.value = isCompact
  const pinia = createPinia()
  setActivePinia(pinia)
  const detail = useSessionDetailStore()
  Object.assign(detail, { name: "team", activeTab: "conv" })
  const index = { meta: {}, targets: ["lead", "coder"] }
  const indexed = vi.spyOn(sessionAPI, "getHistoryIndex").mockResolvedValue(index)
  vi.spyOn(sessionAPI, "getHistoryPage").mockImplementation(async (_name, tab, asked) => {
    const old = [{ role: "user", content: "read back", _history_key: "s0" }]
    const answer = page(asked.after ? [] : asked.before ? old : said(tab))
    answer.history_page.has_older = !asked.after && !asked.before
    return answer
  })
  wrapper = mount(SessionDetail, {
    attachTo: document.body,
    global: { plugins: [pinia], stubs: { OverviewTab: true } },
  })
  await flushPromises()
  const chat = useChatStore("session:team")
  await chat.prefetchOlderHistory("lead")
  chat.materializeOlderHistory("lead")
  detail.activeTab = "overview"
  await flushPromises()
  expect(wrapper.text()).not.toContain("asked lead")
  detail.activeTab = "conv"
  await flushPromises()
  expect(wrapper.text()).toContain("read back")
  expect(indexed).toHaveBeenCalledTimes(1)
  // Find may name another creature than the one that was read.
  detail.activeTab = "overview"
  await flushPromises()
  chat.landing = { tab: "coder", said: { turn: null, text: "answer of coder" } }
  detail.activeTab = "conv"
  await flushPromises()
  expect(wrapper.text()).toContain("answer of coder")
})

it("shows below each answer what its turn changed, also when a turn comes above it", async () => {
  const chat = await read(["lead"])
  const turn = (n) => [
    { id: `u${n}`, role: "user", content: `ask ${n}` },
    {
      id: `a${n}`,
      role: "assistant",
      parts: [
        {
          type: "tool",
          id: `t${n}`,
          jobId: `t${n}`,
          name: "write",
          args: { path: `part_${n}.py` },
          status: "done",
          resultMeta: { change: { id: `c${n}`, path: `part_${n}.py`, hunks: [] } },
        },
        { type: "text", content: `answer ${n}` },
      ],
    },
  ]
  const cards = () => wrapper.findAll(".kt-below-answer").map((card) => card.text())
  chat.messagesByTab.lead = [...turn(2), { id: "u3", role: "user", content: "and then?" }]
  await flushPromises()
  expect(cards()).toHaveLength(1)
  const [second] = cards()
  chat.messagesByTab.lead = [...turn(1), ...chat.messagesByTab.lead]
  await flushPromises()
  expect(cards()).toHaveLength(2)
  expect(cards()[1]).toBe(second)
  // Its calls stand in the row before the approval that lay between them, and so does the card.
  const call = (id) => ({ ...turn(id)[1].parts[0], kind: "tool" })
  const allowed = { role: "ui_event", eventId: "q", replied: true, payload: { job_id: "t4" } }
  chat.messagesByTab.lead = [
    { id: "u4", role: "user", content: "two more" },
    { id: "a4", role: "assistant", parts: [call(4)] },
    { id: "ui_q", ...allowed },
    { id: "a5", role: "assistant", parts: [call(5)] },
  ]
  await flushPromises()
  expect(cards()).toHaveLength(1)
  expect(cards()[0]).toContain("part_4.py")
  expect(cards()[0]).toContain("part_5.py")
  // Find leads to the line that holds the second of them.
  const lit = []
  vi.stubGlobal("CSS", { escape: (text) => text })
  Range.prototype.getBoundingClientRect = () => new DOMRect()
  Element.prototype.scrollIntoView = () => {}
  Element.prototype.animate = function () {
    lit.push(this.dataset.calls)
  }
  chat.landing = { tab: "lead", said: { turn: null, tool: "write", text: "part_5.py" } }
  await vi.waitFor(() => expect(lit).toEqual(["t4\nt5"]))
})

it.each([true, false])("shows the face each creature had (phone: %s)", async (phone) => {
  compact.value = phone
  const creatures = [
    { name: "lead", creature_id: "lead_1", look: "onyx" },
    { name: "coder", creature_id: "coder_1", look: "lapis" },
  ]
  await read(["lead", "coder", "ch:tasks"], undefined, { live_graph_manifest: { creatures } })
  const faces = wrapper.findAll("[role='tab']").map((tab) => tab.find("[data-look]"))
  expect(faces.map((one) => one.exists() && one.attributes("data-look"))).toEqual([
    "onyx",
    "lapis",
    false,
  ])
})
