import { ref } from "vue"
import { describe, expect, it } from "vitest"

import { CHAT_RENDER_MIN_MESSAGES, useChatRenderWindow } from "./chatRenderWindow"

describe("useChatRenderWindow growTail", () => {
  // Each row alone is over the render budget, so only the minimum is mounted.
  const heavy = (n) =>
    Array.from({ length: n }, (_, i) => ({
      id: `m${i}`,
      role: "assistant",
      parts: Array.from({ length: 500 }, (_, p) => ({ type: "tool", id: `${i}-${p}` })),
    }))

  it("mounts more rows past the render budget until the scope is restored", () => {
    const messages = ref(heavy(40))
    const view = useChatRenderWindow(messages, () => "scope")
    const mounted = () => messages.value.length - view.windowStart.value
    const least = mounted()
    view.growTail(5)
    expect(mounted()).toBe(least + 5)
    view.growTail(5)
    expect(mounted()).toBe(least + 10)
    view.growTail(100)
    expect(view.windowStart.value).toBe(0)
    view.restoreHistory()
    expect(mounted()).toBe(least)
    expect(least).toBeGreaterThanOrEqual(CHAT_RENDER_MIN_MESSAGES)
  })
})
