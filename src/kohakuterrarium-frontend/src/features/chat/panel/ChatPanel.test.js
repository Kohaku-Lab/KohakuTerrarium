import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h, onMounted, ref } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import ChatPanel from "./ChatPanel.vue"
import { useChatStore } from "@/features/chat/store/chat"

const mountedWrappers = new Set()

beforeEach(() => {
  const values = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  })
  setActivePinia(createPinia())
})

afterEach(() => {
  for (const wrapper of mountedWrappers) {
    if (wrapper.exists()) wrapper.unmount()
  }
  mountedWrappers.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe("ChatPanel render window", () => {
  function seedMessages(chat, count) {
    chat.messagesByTab = {
      kohaku: Array.from({ length: count }, (_, i) => ({
        id: `m_${i}`,
        role: i % 2 ? "assistant" : "user",
        content: `message ${i}`,
      })),
    }
  }

  it("keeps a later uniquely-id'd message mounted when an earlier message is removed", async () => {
    const chat = useChatStore("graph_1")
    seedMessages(chat, 3)
    const mounts = new Map()
    const MessageStub = defineComponent({
      props: {
        message: { type: Object, required: true },
        messageIdx: { type: Number, required: true },
      },
      setup(props) {
        const messageId = props.message.id
        const expanded = ref(false)
        onMounted(() => mounts.set(messageId, (mounts.get(messageId) || 0) + 1))
        return () =>
          h(
            "button",
            {
              class: "identity-stub",
              "data-index": props.messageIdx,
              "data-message-id": messageId,
              onClick: () => (expanded.value = !expanded.value),
            },
            expanded.value
              ? `expanded:${props.message.content}`
              : `collapsed:${props.message.content}`,
          )
      },
    })
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.activeTab = "kohaku"
    chat.tabs = ["kohaku"]
    const wrapper = mount(ChatPanel, {
      props: {
        instance: {
          id: "graph_1",
          graph_id: "graph_1",
          creatures: [{ name: "kohaku", status: "idle" }],
        },
      },
      global: {
        provide: { chatStore: chat },
        stubs: {
          ChatMessage: MessageStub,
          SiteChip: true,
          StatusDot: true,
        },
      },
    })
    await flushPromises()
    const later = wrapper.get('[data-message-key="m_2"]')
    const laterNode = later.element
    await later.trigger("click")
    expect(later.text()).toBe("expanded:message 2")

    chat.messagesByTab.kohaku.splice(0, 1)
    await flushPromises()

    const retained = wrapper.get('[data-message-key="m_2"]')
    expect(retained.element).toBe(laterNode)
    expect(retained.attributes("data-index")).toBe("1")
    expect(retained.text()).toBe("expanded:message 2")
    expect(mounts.get("m_2")).toBe(1)
  })
})
