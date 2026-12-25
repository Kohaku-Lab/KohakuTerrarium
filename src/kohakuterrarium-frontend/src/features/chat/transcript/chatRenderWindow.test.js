import { ref } from "vue"
import { describe, expect, it } from "vitest"

import { CHAT_RENDER_MIN_MESSAGES, useChatRenderWindow } from "./chatRenderWindow"

const rows = (n, partsOf = () => 0, name = "m") =>
  Array.from({ length: n }, (_, i) => ({
    id: `${name}${i}`,
    role: "assistant",
    parts: Array.from({ length: partsOf(i) }, (_, p) => ({ type: "tool", id: `${i}-${p}` })),
  }))
function open(list) {
  const messages = ref(list)
  const view = useChatRenderWindow(messages, () => "scope")
  const shown = () => {
    const mounted = view.windowMessages.value
    return [mounted[0]?.id, mounted.at(-1)?.id, mounted.length]
  }
  return { messages, view, shown }
}

describe("useChatRenderWindow growTail", () => {
  it("mounts more rows past the render budget until the scope is restored", () => {
    // Each row alone is over the render budget, so only the minimum is mounted.
    const { messages, view } = open(rows(40, () => 500))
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

describe("the rows mounted of a long conversation", () => {
  // Without a bound, opening a long session draws thousands of messages at once.
  it.each([
    ["by their number", () => 0, ["m250", "m449", 200]],
    ["by what they hold", (i) => (i % 2 ? 99 : 0), ["m432", "m449", 18]],
    [
      "and one that is over it alone stays whole",
      (i) => (i === 449 ? 1500 : 0),
      ["m448", "m449", 2],
    ],
  ])("are bounded %s", (_, partsOf, expected) => {
    expect(open(rows(450, partsOf)).shown()).toEqual(expected)
  })

  it("keep their first one while messages come at the end or go at the beginning", () => {
    const { messages, view, shown } = open(rows(450))
    view.expandHistory({ unitBudget: 1000, messageLimit: 200 })
    expect(shown()).toEqual(["m50", "m449", 400])
    messages.value = rows(500)
    expect(shown()).toEqual(["m50", "m499", 450])
    messages.value = messages.value.slice(10)
    expect(shown()).toEqual(["m50", "m499", 450])
  })

  // A history read anew can be shorter or of other messages: the view must not end up at one row.
  it.each([
    ["is shorter", rows(30), ["m0", "m29", 30]],
    ["has other messages", rows(500, undefined, "n"), ["n300", "n499", 200]],
  ])("are those of the end again when a history read anew %s", (_, anew, expected) => {
    const { messages, view, shown } = open(rows(450))
    view.expandHistory({ unitBudget: 1000, messageLimit: 200 })
    messages.value = anew
    expect(shown()).toEqual(expected)
  })
})
