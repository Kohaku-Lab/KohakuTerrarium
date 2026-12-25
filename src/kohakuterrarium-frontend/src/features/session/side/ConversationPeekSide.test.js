/** Another conversation of the session read beside the chat, over the real chat store. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, ref } from "vue"

import ConversationPeekSide from "./ConversationPeekSide.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { terrariumAPI } from "@/platform/api/api"

const INSTANCE = {
  id: "g1",
  graph_id: "g1",
  type: "terrarium",
  creatures: [{ name: "alice" }, { name: "bob" }],
  channels: [{ name: "plan" }],
}
const said = (who) => ({
  events: [
    { type: "user_message", event_id: 1, content: `asked ${who}`, _history_key: "e:1" },
    { type: "text", event_id: 2, content: `answer of ${who}`, _history_key: "e:2" },
  ],
  messages: [],
  live_job_ids: [],
  is_processing: false,
  history_page: {
    version: 1,
    stream: "events",
    history_id: who,
    before: "b1",
    after: "a2",
    has_older: false,
    has_newer: false,
    reset_required: false,
  },
})

let wrapper, chat, api
const looked = ref("bob")
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  looked.value = "bob"
  chat = useChatStore("g1")
  Object.assign(chat, {
    _instanceId: "g1",
    _instanceGraphId: "g1",
    _instanceType: "terrarium",
    _historyLoaded: true,
    wsStatus: "open",
  })
  chat._addTab("alice")
  chat.activeTab = "alice"
  api = vi
    .spyOn(terrariumAPI, "getHistoryPage")
    .mockImplementation(async (_, target) => said(target))
})
afterEach(() => {
  wrapper?.unmount()
  chat._cleanup()
  vi.restoreAllMocks()
})
async function look() {
  const Host = defineComponent({
    setup() {
      provideSessionV2(createSessionV2({ instance: ref(INSTANCE), instanceId: ref("g1"), chat }))
      const payload = computed(() => ({ key: looked.value }))
      return () => h(ConversationPeekSide, { payload: payload.value })
    },
  })
  wrapper = mount(Host, { attachTo: document.body })
  await flushPromises()
}

it("reads a conversation nobody opened yet, tells why it cannot, and leaves the chat where it is", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {})
  api.mockRejectedValueOnce(new Error("offline"))
  await look()
  expect(wrapper.text()).toContain("offline")
  await wrapper.get("[data-history-retry]").trigger("click")
  await vi.waitFor(() => expect(wrapper.text()).toContain("answer of bob"))
  looked.value = "ch:plan"
  await vi.waitFor(() => expect(wrapper.text()).toContain("asked ch:plan"))
  expect(wrapper.text()).not.toContain("answer of bob")
  expect(chat.activeTab).toBe("alice")
})

it("counts what it shows as read, and nothing once it is closed", async () => {
  looked.value = "ch:plan"
  await look()
  await vi.waitFor(() => expect(wrapper.text()).toContain("asked ch:plan"))
  const speak = (n) =>
    chat._onMessage({
      type: "channel_message",
      channel: "plan",
      sender: "bob",
      content: `more ${n}`,
      message_id: `m${n}`,
    })
  speak(10)
  await flushPromises()
  expect(wrapper.text()).toContain("more 10")
  expect(chat.unreadCounts["ch:plan"] || 0).toBe(0)
  wrapper.unmount()
  wrapper = null
  speak(20)
  await flushPromises()
  expect(chat.unreadCounts["ch:plan"]).toBe(1)
})
