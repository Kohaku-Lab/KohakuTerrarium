import { flushPromises, shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { reactive } from "vue"

const conversations = reactive({ liveRows: [], fetchAll: vi.fn(async () => {}) })
vi.mock("@/features/shell/store/conversations", () => ({
  useConversationsStore: () => conversations,
}))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  terrariumAPI: { listCreatureJobs: vi.fn(async () => []) },
}))

import SessionShellV2 from "./SessionShellV2.vue"
import SessionBar from "@/features/session/bar/SessionBar.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { _resetWaitingForTests, useWaiting } from "@/features/shell/waiting/useWaiting"
import { leaveFirstMessage } from "@/features/shell/newSession/firstMessage"
import { useChatStore } from "@/features/chat/store/chat"

beforeEach(() => setActivePinia(createPinia()))

it("a creature at work before the chat connected counts as working", async () => {
  const running = { state: "running" }
  conversations.liveRows = [
    { runtime_id: "g1", creatures: [{ name: "worker", creature_id: "w1", turn: running }] },
  ]
  const chat = useChatStore()
  const instance = { id: "g1", graph_id: "g1", creatures: [{ name: "worker" }], channels: [] }
  shallowMount(SessionShellV2, { props: { instance, instanceId: "g1" } })
  await flushPromises()
  expect(chat.processingByTab.worker).toBeUndefined()
  chat.wsStatus = "open"
  await flushPromises()
  expect(chat.processingByTab.worker).toBe(true)
})

it("a question leads to the chat of its own session, open or opened just now", async () => {
  _resetWaitingForTests()
  conversations.liveRows = []
  const pages = {}
  const mountSession = (id) => {
    const Bar = {
      setup() {
        pages[id] = useSessionV2()
        return () => null
      },
    }
    const instance = { id, graph_id: id, creatures: [{ name: "coder" }], channels: [] }
    return shallowMount(SessionShellV2, {
      props: { instance, instanceId: id },
      global: { stubs: { [SessionBar.__name]: Bar } },
    })
  }
  mountSession("s1")
  mountSession("s2")
  pages.s1.setTab("status")
  pages.s2.setTab("status")
  const { led } = useWaiting()
  led.value = "s1"
  await flushPromises()
  expect([pages.s1.tab.value, pages.s2.tab.value, led.value]).toEqual(["chat", "status", ""])

  led.value = "s2"
  await flushPromises()
  pages.s2.setTab("status")
  led.value = "s2"
  mountSession("s2")
  await flushPromises()
  expect(pages.s2.tab.value).toBe("chat")
  _resetWaitingForTests()
})

it("a message left for the session is sent in its chat, whatever page is open", async () => {
  conversations.liveRows = []
  let page
  const Bar = {
    setup() {
      page = useSessionV2()
      return () => null
    },
  }
  const instance = { id: "s3", graph_id: "s3", creatures: [{ name: "guide" }], channels: [] }
  const chat = useChatStore()
  chat._instanceId = "s3"
  shallowMount(SessionShellV2, {
    props: { instance, instanceId: "s3" },
    global: { stubs: { [SessionBar.__name]: Bar } },
  })
  page.setTab("graph")
  await flushPromises()
  expect(page.tab.value).toBe("graph")
  leaveFirstMessage("s3", { text: "Ask" })
  await flushPromises()
  expect(page.tab.value).toBe("chat")
})
