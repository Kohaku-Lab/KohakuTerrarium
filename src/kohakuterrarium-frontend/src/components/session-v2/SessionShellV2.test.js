import { flushPromises, shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { reactive } from "vue"

const conversations = reactive({ liveRows: [], fetchAll: vi.fn(async () => {}) })
vi.mock("@/stores/conversations", () => ({ useConversationsStore: () => conversations }))
vi.mock("@/utils/api", async (original) => ({
  ...(await original()),
  terrariumAPI: { listCreatureJobs: vi.fn(async () => []) },
}))

import SessionShellV2 from "./SessionShellV2.vue"
import { useChatStore } from "@/stores/chat"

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
