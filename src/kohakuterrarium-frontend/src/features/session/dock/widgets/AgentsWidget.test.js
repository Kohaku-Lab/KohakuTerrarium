import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"
import AgentsWidget from "./AgentsWidget.vue"
import ConversationRail from "@/features/session/chat/columns/ConversationRail.vue"
import ConversationStrip from "@/features/session/chat/ConversationStrip.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useChatStore } from "@/features/chat/store/chat"
import { agentAPI, terrariumAPI } from "@/platform/api/api"

let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})
afterEach(() => {
  wrapper?.unmount()
  useChatStore()._cleanup()
  vi.restoreAllMocks()
})
it.each([false, true])("renames a live agent across widget and chat, solo=%s", async (solo) => {
  let finish
  const response = () =>
    new Promise((resolve) => {
      finish = resolve
    })
  const within = vi.spyOn(agentAPI, "renameWithin").mockImplementation(response)
  const single = vi.spyOn(agentAPI, "rename").mockImplementation(response)
  const history = vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue({
    events: [],
    messages: [{ role: "assistant", content: "Keep transcript" }],
  })
  const chat = useChatStore()
  chat._instanceId = chat._instanceGraphId = "g1"
  chat.tabs = ["alice", "bob"]
  chat.activeTab = "alice"
  chat.messagesByTab.alice = [{ id: "m", role: "assistant", content: "Keep transcript" }]
  chat.queuedMessagesByTab.alice = [{ id: "q", content: "queued" }]
  localStorage.setItem("kt.chat.draft.g1.alice", "draft")
  const instance = ref({
    id: "g1",
    type: solo ? "creature" : "terrarium",
    creatures: [
      { name: "alice", creature_id: "a" },
      { name: "bob", creature_id: "b" },
    ],
    channels: [],
  })
  const refresh = vi.fn()
  wrapper = mount(
    defineComponent({
      setup() {
        provideSessionV2(createSessionV2({ instance, instanceId: ref("g1"), chat, refresh }))
        return () => h("div", [h(AgentsWidget), h(ConversationRail), h(ConversationStrip)])
      },
    }),
  )
  const widget = wrapper.get('[data-test="v2-widget-agents"]')
  await widget.get(".font-medium").trigger("dblclick")
  await widget.get("input").setValue("renamed")
  await widget.get("input").trigger("blur")
  instance.value = { ...instance.value, creatures: instance.value.creatures.map((c) => ({ ...c })) }
  finish({ name: "renamed" })
  await flushPromises()
  if (solo) expect(single).toHaveBeenCalledExactlyOnceWith("a", "renamed")
  else expect(within).toHaveBeenCalledExactlyOnceWith("g1", "a", "renamed")
  expect(instance.value.creatures[0].name).toBe("renamed")
  expect(wrapper.findAll('[data-test="switch-renamed"]')).toHaveLength(2)
  expect(chat.activeTab).toBe("renamed")
  expect(chat.messagesByTab.renamed[0].content).toBe("Keep transcript")
  expect(chat.queuedMessagesByTab.renamed[0].content).toBe("queued")
  expect(localStorage.getItem("kt.chat.draft.g1.renamed")).toBe("draft")
  expect(refresh).toHaveBeenCalledOnce()
  expect(history).toHaveBeenCalledWith("g1", "renamed", expect.anything())
})
