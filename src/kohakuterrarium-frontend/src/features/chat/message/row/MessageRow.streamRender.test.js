import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("mermaid", () => ({
  default: { initialize: vi.fn(), render: vi.fn(async () => ({ svg: "<svg></svg>" })) },
}))

import { STREAM_PACE_MS } from "./pacedContent.js"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { useChatStore } from "@/features/chat/store/chat"

const tool = (id) => ({
  type: "tool",
  kind: "tool",
  id,
  jobId: id,
  name: "read",
  args: {},
  status: "done",
  result: "ok",
  tools_used: [],
  children: [],
})

function streamingReply(chat) {
  const message = {
    id: "a1",
    role: "assistant",
    parts: [
      { type: "text", content: "Plan:\n", _streaming: false },
      tool("t1"),
      { type: "text", content: "Then:\n", _streaming: false },
      tool("t2"),
      tool("t3"),
      tool("t4"),
    ],
    turnIndex: 1,
    branchId: 1,
    latestBranch: 1,
    _streaming: true,
  }
  chat.messagesByTab.main = [message]
  chat.activeTab = "main"
  return chat.messagesByTab.main[0]
}

describe("MessageRow while its reply streams", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("redraws only the growing text part per chunk, and builds no message text for decorators", async () => {
    const chat = useChatStore()
    const message = streamingReply(chat)
    const updates = {}
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "main" },
      global: {
        mixins: [
          {
            beforeUpdate() {
              const name = this.$.type.name || this.$.type.__name || "anon"
              updates[name] = (updates[name] || 0) + 1
            },
          },
        ],
      },
    })
    chat._appendStreamChunk("main", "start ")
    await nextTick()
    for (const key of Object.keys(updates)) delete updates[key]

    for (let i = 0; i < 30; i++) {
      chat._appendStreamChunk("main", `word${i} `)
      await nextTick()
    }
    await new Promise((resolve) => setTimeout(resolve, STREAM_PACE_MS + 40))
    await nextTick()

    expect(wrapper.text()).toContain("word29")
    expect(updates.ToolCallBlock || 0).toBe(0)
    expect(updates.ToolCallBatch || 0).toBe(0)
    expect(updates.MessageDecorators || 0).toBe(0)
    expect(updates.ConversationMessage || 0).toBe(0)
    expect(updates.MessageRow || 0).toBe(0)
  })

  it("still hands the full reply text to a decorator or action that reads it", async () => {
    const chat = useChatStore()
    const message = streamingReply(chat)
    const wrapper = mount(ChatMessage, { props: { message, messageIdx: 0, tabId: "main" } })
    chat._appendStreamChunk("main", "tail")
    await nextTick()
    const row = wrapper.findComponent({ name: "MessageRow" })
    const info = row.vm.$.setupState.messageInfo
    expect(info.text).toBe("Plan:\nThen:\ntail")
    expect({ ...info }).toMatchObject({
      id: "a1",
      role: "assistant",
      turn: 1,
      tab: "main",
      text: "Plan:\nThen:\ntail",
    })
  })
})
