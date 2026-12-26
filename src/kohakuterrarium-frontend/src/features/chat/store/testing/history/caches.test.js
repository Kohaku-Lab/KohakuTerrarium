import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"

describe("chat store long-session raw caches", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  function branchedHistory(turns = 300) {
    const events = []
    for (let turn = 1; turn <= turns; turn++) {
      const path = Array.from({ length: turn - 1 }, (_, index) => [index + 1, 1])
      for (const type of ["user_message", "text_chunk", "processing_end"]) {
        events.push({
          type,
          content: `turn ${turn}`,
          event_id: events.length + 1,
          turn_index: turn,
          branch_id: 1,
          parent_branch_path: path,
        })
      }
    }
    return events
  }

  function countingWalks(events) {
    const counter = { walks: 0 }
    const proxy = new Proxy(events, {
      get(target, key, receiver) {
        if (key === Symbol.iterator || key === "find") counter.walks += 1
        return Reflect.get(target, key, receiver)
      },
    })
    return { proxy, counter }
  }

  const streamed = (chat) => chat.messagesByTab.main.at(-1)?.parts?.[0]?.content || ""

  it("walks the cached history a bounded number of times for a whole streamed turn", () => {
    const chat = useChatStore("performance")
    chat.messagesByTab = { main: [] }
    const { proxy, counter } = countingWalks(branchedHistory())
    chat._setEvents("main", proxy)
    const at = { source: "main", turn_index: 301, branch_id: 1 }

    chat._onMessage({ type: "processing_start", ...at })
    counter.walks = 0
    for (let index = 0; index < 500; index++) {
      chat._onMessage({ type: "text", content: "x", ...at })
      chat._onMessage({ type: "tool_args_progress", name: "write", chars: index, ...at })
      chat.toolArgsProgressForTab("main")
    }

    expect(streamed(chat)).toHaveLength(500)
    expect(counter.walks).toBeLessThanOrEqual(8)
  })

  it("answers again for a changed branch view over the same cached history", () => {
    const chat = useChatStore("performance")
    chat.messagesByTab = { main: [] }
    const events = branchedHistory(3)
    events.push({
      type: "user_message",
      content: "edited",
      event_id: 100,
      turn_index: 2,
      branch_id: 2,
      parent_branch_path: [[1, 1]],
    })
    chat._setEvents("main", events)
    const at = { type: "text", source: "main", turn_index: 3, branch_id: 1 }

    chat.branchViewByTab = { main: { 2: 1 } }
    chat._onMessage({ ...at, content: "a" })
    expect(streamed(chat)).toBe("a")

    chat.branchViewByTab = { main: { 2: 2 } }
    chat._onMessage({ ...at, content: "b" })
    expect(streamed(chat)).toBe("a")

    chat.branchViewByTab = { main: { 2: 1 } }
    chat._onMessage({ ...at, content: "c" })
    expect(streamed(chat)).toBe("ac")
  })

  it("answers again once the cached history is replaced", () => {
    const chat = useChatStore("performance")
    chat.messagesByTab = { main: [] }
    const events = branchedHistory(3)
    chat._setEvents("main", events)
    const at = { type: "text", source: "main", turn_index: 3, branch_id: 1 }

    chat._onMessage({ ...at, content: "a" })
    expect(streamed(chat)).toBe("a")

    chat._setEvents("main", [
      ...events,
      { type: "user_message", event_id: 101, turn_index: 3, branch_id: 2, parent_branch_path: [] },
    ])
    chat._onMessage({ ...at, content: "b" })
    expect(streamed(chat)).toBe("a")
  })
})
