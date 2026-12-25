/**
 * A conversation as it is read, over the real chat store: what its history says
 * besides the messages, the way back to the newest one, and what failed.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, nextTick } from "vue"

import ChatTranscript from "./ChatTranscript.vue"
import ConversationError from "./ConversationError.vue"
import { useConversation } from "./useConversation"
import { useChatStore } from "@/features/chat/store/chat"
import { sessionAPI, terrariumAPI } from "@/platform/api/api"

let wrapper, chat
const user = (n) => ({
  type: "user_message",
  event_id: n,
  content: `message ${n}`,
  _history_key: `e:${n}`,
})
function page(events, more = {}, answer = {}) {
  return {
    events,
    messages: [],
    live_job_ids: [],
    is_processing: false,
    history_page: {
      version: 1,
      stream: "events",
      history_id: "history",
      before: events[0]?._history_key || "none",
      after: events.at(-1)?._history_key || "none",
      has_older: false,
      has_newer: false,
      reset_required: false,
      ...more,
    },
    ...answer,
  }
}

const Reader = defineComponent({
  setup() {
    const conversation = useConversation({
      chat,
      tabKey: computed(() => chat.activeTab),
      instanceId: computed(() => "graph"),
      saved: true,
    })
    return () => [h(ConversationError, { conversation }), h(ChatTranscript, { conversation })]
  },
})
async function read() {
  wrapper = mount(Reader, {
    attachTo: document.body,
    global: { provide: { chatStore: chat }, stubs: { Transition: true } },
  })
  await flushPromises()
}
const ids = () =>
  wrapper.findAll("[data-message-id]").map((row) => row.attributes("data-message-id"))
const alert = () => wrapper.find("[role='alert']")

beforeEach(() => {
  setActivePinia(createPinia())
  chat = useChatStore("graph")
  chat._instanceId = "graph"
  chat._instanceGraphId = "graph"
  chat.tabs = ["root", "other"]
  chat.activeTab = "root"
  chat.messagesByTab = { root: [], other: [{ id: "other", role: "user", content: "other tab" }] }
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  chat._cleanup()
  vi.restoreAllMocks()
})

// A move told live and found again in the history must be one line, at its place.
it("says once, in its place, that the workspace moved: live and after reopening", async () => {
  const text = "The working folder was changed from C:\\old to C:\\new"
  const move = {
    type: "workspace_moved",
    event_id: 4,
    notice: `[system] ${text}`,
    agent: "root",
    source: "root",
  }
  const reply = { type: "text", event_id: 3, content: "Finishing up", _history_key: "e:3" }
  const notice = { ...move, _history_key: "e:4" }
  const older = { has_older: true }
  const history = vi
    .spyOn(terrariumAPI, "getHistoryPage")
    .mockResolvedValueOnce(page([user(2)], older))
    .mockResolvedValueOnce(page([reply, notice]))
    .mockResolvedValueOnce(page([user(1)]))
    .mockResolvedValueOnce(page([user(1), user(2), reply, notice, user(5)]))
  await chat.initHistoryPage("root")
  await read()

  chat._onMessage({ type: "text", source: "root", content: reply.content })
  chat._onMessage(move)
  chat._onMessage(move)
  await flushPromises()
  const lines = () => wrapper.findAll(".kt-conversation-system").map((row) => row.text())
  expect(lines()).toEqual([text])
  expect(ids().at(-1)).toBe("workspace_moved_4")

  chat.processingByTab.root = false
  await chat.prefetchOlderHistory("root")
  chat.materializeOlderHistory("root")
  await flushPromises()
  expect(lines()).toEqual([text])
  expect(ids()).toEqual(["h_e:1", "h_e:2", "h_e:3", "workspace_moved_4"])

  await chat.initHistoryPage("root")
  chat._onMessage(move)
  await flushPromises()
  expect(history).toHaveBeenCalledTimes(4)
  expect(lines()).toEqual([text])
  expect(ids()).toEqual(["h_e:1", "h_e:2", "h_e:3", "workspace_moved_4", "h_e:5"])
})

it("offers to read a history that changed anew, and says why that failed", async () => {
  const api = vi
    .spyOn(terrariumAPI, "getHistoryPage")
    .mockResolvedValueOnce(page([user(400)], { has_older: true }))
    .mockResolvedValueOnce(page([], { reset_required: true }))
    .mockRejectedValueOnce({ response: { data: { detail: "the disk is gone" } } })
    .mockResolvedValueOnce(page([user(600)]))
  await chat.initHistoryPage("root")
  await read()
  await chat.prefetchOlderHistory("root")
  await flushPromises()
  const anew = () => wrapper.find("[data-history-reset]")
  await anew().trigger("click")
  await flushPromises()
  expect(alert().text()).toContain("the disk is gone")
  expect(ids()).toEqual(["h_e:400"])

  await anew().trigger("click")
  await flushPromises()
  expect(api).toHaveBeenCalledTimes(4)
  expect(ids()).toEqual(["h_e:600"])
  expect(anew().exists()).toBe(false)
  expect(alert().exists()).toBe(false)
})

it("tells that earlier messages could not be read, and reads them when asked again", async () => {
  vi.spyOn(console, "warn").mockImplementation(() => {})
  const api = vi
    .spyOn(terrariumAPI, "getHistoryPage")
    .mockResolvedValueOnce(page([user(2)], { has_older: true }))
    .mockRejectedValue(new Error("offline"))
  await chat.initHistoryPage("root")
  await read()
  await wrapper.get(".kt-transcript-earlier").trigger("click")
  const retry = () => wrapper.find("[data-history-retry]")
  await vi.waitFor(() => expect(retry().exists()).toBe(true), { timeout: 5000 })
  expect(ids()).toEqual(["h_e:2"])
  api.mockResolvedValue(page([user(1)]))
  await retry().trigger("click")
  await vi.waitFor(() => expect(ids()).toEqual(["h_e:1", "h_e:2"]))
  expect(wrapper.get("[data-history-top]").attributes("data-history-top")).toBe("start")
})

it("reads a message whole that came cut, and tells when it cannot, only where it was asked", async () => {
  const record = {
    content: "preview",
    sender: "worker",
    _history_key: "c:1",
    _history_truncated: true,
    _history_detail: "opaque",
  }
  const cut = page([], { stream: "channel" }, { messages: [record] })
  vi.spyOn(sessionAPI, "getHistoryPage").mockResolvedValue(cut)
  const detail = vi
    .spyOn(sessionAPI, "getHistoryDetail")
    .mockRejectedValueOnce(new Error("offline"))
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue({
      record: { ...record, content: "complete channel message", _history_truncated: false },
      history_page: cut.history_page,
    })
  await chat.initHistoryPage("root", { kind: "saved", sessionName: "saved" })
  await read()
  const whole = () => wrapper.find('[data-history-detail="c:1"]')
  await whole().trigger("click")
  await flushPromises()
  expect(alert().text()).toContain("offline")
  await alert().get("button").trigger("click")
  expect(alert().exists()).toBe(false)

  // Another conversation does not say what went wrong in this one.
  await whole().trigger("click")
  chat.activeTab = "other"
  await flushPromises()
  expect(alert().exists()).toBe(false)
  chat.activeTab = "root"
  await flushPromises()

  await whole().trigger("click")
  await flushPromises()
  expect(detail).toHaveBeenLastCalledWith("saved", "root", {
    stream: "channel",
    history_id: "history",
    ref: "opaque",
  })
  expect(wrapper.text()).toContain("complete channel message")
  expect(whole().exists()).toBe(false)
})

it("leads a reader who scrolled up back to the newest message", async () => {
  vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue(page([user(1), user(2)]))
  await chat.initHistoryPage("root")
  await read()
  const view = wrapper.get(".kt-transcript-viewport").element
  Object.defineProperty(view, "clientHeight", { configurable: true, value: 200 })
  Object.defineProperty(view, "scrollHeight", { configurable: true, value: 2000 })
  const frame = async () => {
    await new Promise((done) => requestAnimationFrame(done))
    await nextTick()
  }
  const jump = () => view.querySelector("[data-test='jump-to-latest']")
  view.scrollTop = 1800
  view.dispatchEvent(new Event("scroll"))
  await frame()
  expect(jump()).toBe(null)
  view.dispatchEvent(new WheelEvent("wheel", { deltaY: -400 }))
  view.scrollTop = 1200
  view.dispatchEvent(new Event("scroll"))
  await frame()
  jump().click()
  await vi.waitFor(() => expect(view.scrollTop).toBeGreaterThanOrEqual(1800))
  await vi.waitFor(() => expect(jump()).toBe(null))
})
