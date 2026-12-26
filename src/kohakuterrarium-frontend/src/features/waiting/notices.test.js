import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { effectScope } from "vue"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ listOpen: vi.fn(async () => []) }))
const outside = vi.hoisted(() => ({ list: vi.fn(), answer: vi.fn(async () => {}) }))
vi.mock("@/platform/api/api", () => ({ sessionAPI: api }))
vi.mock("@/features/symbionts/api", () => ({ symbiontsAPI: outside }))

import {
  clearAttentionRegistry,
  createAttentionState,
  publishAttention,
  reduceAttention,
  reduceAttentionEdge,
  subscribeAttentionEdges,
} from "@/state/attention/attention"
import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import { useChatStore } from "@/features/chat/store/chat"
import { LOOK_MS, useWaitingNotices } from "@/features/waiting/notices"
import { _resetWaitingForTests, useWaiting } from "@/features/waiting/useWaiting"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"

const row = (id, ...asks) => ({
  id,
  runtime_id: id,
  session_id: id,
  config_name: "ada",
  is_live: true,
  running: true,
  waiting: asks.map((ask) => ask.creature),
  asks,
})
const ask = (id, creature = "ada") => ({ id, creature, text: `Is it ${id}?`, count: 1 })
let told, stop, scope

async function list(...rows) {
  api.listOpen.mockResolvedValue(rows)
  await useConversationsStore().fetchAll({ force: true })
  await flushPromises()
}

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  clearAttentionRegistry()
  _resetWaitingForTests()
  api.listOpen.mockClear()
  outside.list.mockReset().mockResolvedValue({ symbionts: [], invitations: [] })
  told = []
  stop = subscribeAttentionEdges((edge) => told.push(edge))
  scope = effectScope()
  scope.run(useWaitingNotices)
})
afterEach(() => {
  scope.stop()
  stop()
  _resetWaitingForTests()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

it("tells of a new question in a session nobody opened, once, and leads there", async () => {
  await list(row("g1", ask("old")))
  expect(told).toEqual([])
  await list(row("g1", ask("old")), row("g2", ask("q1")))
  await list(row("g1", ask("old")), row("g2", ask("q1")))
  expect(told).toHaveLength(1)
  expect(told[0]).toMatchObject({
    kind: "waiting-input",
    scope: "g2",
    tab: "ada",
    target: "ada",
    eventId: "q1",
    summary: "Is it q1?",
  })
  told[0].open()
  expect(useTabsStore().tabs.map((tab) => tab.id)).toContain("attach:g2")

  const i18n = useI18n()
  await list({ ...row("g2", ask("q2")), title: "Paint" })
  expect(told.map((edge) => edge.eventId)).toEqual(["q1", "q2"])
  expect(told[1].target).toBe("Paint · ada")

  // An approval is told in the words of the page, with what it is for.
  const write = { ...ask("q3"), tool: "write", text: "C:/work/notes.md" }
  await list(row("g2", write))
  expect(told[2].summary).toBe(i18n.t("touch.ask.do.write", { what: "notes.md" }))
})

it("tells of one restart once, however many sessions it cut off, and leads to the list", async () => {
  const cut = (id) => ({
    ...row(id),
    cut_off: [{ id: "cut_off:b1", creatures: ["ada", "bob"], at: 5 }],
  })
  await list(row("g1"), row("g2"), row("g3"))
  await list(cut("g1"), cut("g2"), row("g3"))
  await list(cut("g1"), cut("g2"), cut("g3"))
  expect(told.map((edge) => edge.eventId)).toEqual(["cut_off:b1"])
  expect(told[0].body).toBe(useI18n().t("node.cutOff.toldMany", { n: 2 }))
  // The end of the creatures' process alone is not called a restart.
  const crash = { id: "cut_off:b2", creatures: ["ada"], at: 6, crashed: true }
  const crashed = { ...row("g4"), title: "Paint", cut_off: [crash] }
  await list(cut("g1"), cut("g2"), row("g3"), crashed)
  expect(told[1].body).toBe(useI18n().t("node.crashed.told", { target: "Paint · ada" }))
  const end = { id: "cut_off:b3", creatures: ["ada"], at: 7, unexpected: true }
  const ended = { ...row("g5"), title: "Paint", cut_off: [end] }
  await list(cut("g1"), cut("g2"), row("g3"), crashed, ended)
  expect(told[2].body).toBe(useI18n().t("node.ended.told", { target: "Paint · ada" }))
  // It is over when the last of them goes on.
  await list(row("g1"), cut("g2"), row("g3"))
  expect(useWaiting().isOver("cut_off:b1", "g1")).toBe(false)
  await list(row("g1"), row("g2"), row("g3"))
  expect(useWaiting().isOver("cut_off:b1", "g1")).toBe(true)
})

it("has what an agent that manages KT from outside asks, tells of it and leads to its page", async () => {
  const asked = (...ids) => {
    const questions = ids.map((id) => ({
      id: `${id}-1`,
      type: "ask_text",
      spec: { question_id: id, number: 1, title: `Take ${id}?`, wait: false },
    }))
    return { symbionts: [{ id: "s1", name: "Ada", questions }] }
  }
  _resetWaitingForTests()
  scope.stop()
  setActivePinia(createPinia())
  let arrive
  outside.list.mockReturnValue(new Promise((resolve) => (arrive = resolve)))
  scope = effectScope()
  scope.run(useWaitingNotices)
  await list()
  arrive(asked("q_00000a"))
  await flushPromises()
  expect(told).toEqual([])
  outside.list.mockResolvedValue(asked("q_00000a", "q_00000b"))
  await vi.advanceTimersByTimeAsync(10_000)
  expect(told.map((edge) => [edge.target, edge.summary])).toEqual([["Ada", "Take q_00000b?"]])
  told[0].open()
  expect(useTabsStore().tabs.map((tab) => tab.id)).toContain("symbiont:s1")

  const waiting = useWaiting()
  expect([waiting.all.value.length, waiting.items.value.length]).toEqual([2, 0])
  waiting.answer(waiting.all.value[0], "yes", {})
  expect(outside.answer).toHaveBeenCalledWith("s1", "q_00000a-1", "yes", {})
})

it("tells of a question of an open chat once, whether it came by its stream or with its history", async () => {
  await list()
  const chat = useChatStore("g1")
  chat._instanceGraphId = "g1"
  chat.messagesByTab = {
    ada: [{ role: "ui_event", uiEventType: "ask_text", eventId: "q1", interactive: true }],
  }
  const event = { type: "ask_text", interactive: true, event_id: "q1" }
  const { state } = reduceAttentionEdge(createAttentionState(), event, { scope: "g1", tab: "ada" })
  publishAttention("g1", "ada", state, event)
  await list(row("g1", ask("q1")))
  publishAttention("g1", "ada", createAttentionState(), null)
  await list(row("g1", ask("q1")))
  expect(told.map((edge) => edge.eventId)).toEqual(["q1"])

  // The connection was away while the next one was asked.
  const payload = { question_id: "q_1", title: "Which?", options: [{ id: "1", label: "Red" }] }
  chat.messagesByTab.ada.push({
    role: "ui_event",
    uiEventType: "selection",
    eventId: "q2",
    interactive: true,
    payload,
  })
  chat.messagesByTab.ada[0].replied = true
  const next = { type: "selection", interactive: true, event_id: "q2", payload, history: true }
  publishAttention("g1", "ada", reduceAttention(createAttentionState(), next), null)
  await flushPromises()
  expect(told[1]).toMatchObject({ scope: "g1", tab: "ada", eventId: "q2", choices: ["Red"] })
  await list(row("g1", ask("q2")))
  expect(told).toHaveLength(2)
})

it("does not tell of a question that waits already when its session is opened", async () => {
  await list()
  const chat = useChatStore("g1")
  chat._instanceGraphId = "g1"
  chat.messagesByTab = {
    ada: [{ role: "ui_event", uiEventType: "ask_text", eventId: "q1", interactive: true }],
  }
  const event = { type: "ask_text", interactive: true, event_id: "q1", history: true }
  publishAttention("g1", "ada", reduceAttention(createAttentionState(), event), null)
  await list(row("g1", ask("q1")))
  expect(told).toEqual([])
})

it("tells whether a question is over, and leads to its session then", async () => {
  const waiting = useWaiting()
  expect(waiting.isOver("q1", "g1")).toBe(false)
  const several = { ...ask("q2"), count: 2 }
  await list(row("g1", ask("q1")), row("g2", several))
  const over = () => ["q1", "q2", "q3"].map((id, at) => waiting.isOver(id, at ? "g2" : "g1"))
  // Of the second session only one of two questions is named.
  expect(over()).toEqual([false, false, false])
  await list(row("g1"), row("g2", ask("q2")))
  expect(over()).toEqual([true, false, true])
  waiting.openQuestion("q1", "g1")
  await flushPromises()
  expect(useTabsStore().tabs.map((tab) => tab.id)).toEqual(expect.arrayContaining(["attach:g1"]))
})

it("looks by itself only in a hidden page that shows it somewhere", async () => {
  const { state } = useAttentionPrefs()
  Object.assign(state, { dynamicTitle: false, faviconBadge: false })
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true)
  await vi.advanceTimersByTimeAsync(LOOK_MS)
  expect(api.listOpen).not.toHaveBeenCalled()
  state.systemNotifications = true
  await vi.advanceTimersByTimeAsync(LOOK_MS)
  expect(api.listOpen).toHaveBeenCalledTimes(1)
  hidden.mockReturnValue(false)
  await vi.advanceTimersByTimeAsync(LOOK_MS)
  expect(api.listOpen).toHaveBeenCalledTimes(1)
  hidden.mockReturnValue(true)
  scope.stop()
  await vi.advanceTimersByTimeAsync(LOOK_MS)
  expect(api.listOpen).toHaveBeenCalledTimes(1)
  state.systemNotifications = false
  Object.assign(state, { dynamicTitle: true, faviconBadge: true })
})
