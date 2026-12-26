import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { clearAttentionRegistry, subscribeAttention } from "@/state/attention/attention"
import { useChatStore } from "@/features/chat/store/chat"

function streamingStore() {
  const chat = useChatStore("stream-attention")
  chat.messagesByTab = { main: [] }
  chat.activeTab = "main"
  chat._historyLoaded = true
  return chat
}

describe("chat store attention while a reply streams", () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => clearAttentionRegistry())

  it("does not notify attention listeners or replace the attention state per text chunk", () => {
    const chat = streamingStore()
    chat._onMessage({ type: "processing_start", source: "main" })
    const seen = []
    const stop = subscribeAttention(() => seen.push(1))
    const before = chat.attentionByTab.main

    for (let i = 0; i < 50; i++) chat._onMessage({ type: "text", source: "main", content: "word " })

    stop()
    expect(seen).toHaveLength(0)
    expect(chat.attentionByTab.main).toBe(before)
    expect(chat.messagesByTab.main[0].parts[0].content).toBe("word ".repeat(50))
  })

  it("still raises attention edges for the frames that change it", () => {
    const chat = streamingStore()
    const seen = []
    const stop = subscribeAttention(() => seen.push(1))
    chat._onMessage({ type: "processing_start", source: "main" })
    chat._onMessage({ type: "text", source: "main", content: "done" })
    chat._onMessage({ type: "processing_end", source: "main" })
    stop()

    expect(seen.length).toBeGreaterThanOrEqual(2)
    expect(chat.attentionByTab.main.completed).toBe(1)
    expect(chat.attentionByTab.main.processing).toBe(false)
  })
})

describe("work noted for a creature the store heard nothing of", () => {
  beforeEach(() => setActivePinia(createPinia()))
  const jobs = () => ({ python_1: { name: "python", type: "tool", startedAt: Date.now() - 3000 } })

  it("counts it as working until its own end arrives", () => {
    const chat = streamingStore()
    chat.noteWork("scout", jobs())
    expect(chat.processingByTab.scout).toBe(true)
    expect(chat.runningJobs.python_1.tab).toBe("scout")
    chat._onMessage({
      type: "activity",
      activity_type: "tool_done",
      source: "scout",
      name: "python",
      job_id: "python_1",
    })
    chat._onMessage({ type: "processing_end", source: "scout" })
    expect([chat.processingByTab.scout, chat.runningJobs]).toEqual([false, {}])
  })
})
