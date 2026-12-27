import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createApp, effectScope, ref } from "vue"

import { BEHIND_TAB, STREAM_PACE_MS, usePacedContent } from "./pacedContent.js"

function setHidden(value) {
  Object.defineProperty(document, "hidden", { configurable: true, get: () => value })
  document.dispatchEvent(new Event("visibilitychange"))
}

describe("usePacedContent", () => {
  let scope
  let content
  let streaming
  let shown

  beforeEach(() => {
    vi.useFakeTimers()
    setHidden(false)
    content = ref("a")
    streaming = ref(true)
    scope = effectScope()
    scope.run(() => {
      shown = usePacedContent(
        () => content.value,
        () => streaming.value,
      )
    })
  })

  afterEach(() => {
    scope.stop()
    setHidden(false)
    vi.useRealTimers()
  })

  it("lets many streamed chunks through as one update per pace window", () => {
    for (let i = 0; i < 50; i += 1) content.value += "b"
    expect(shown.value).toBe("a")
    vi.advanceTimersByTime(STREAM_PACE_MS)
    expect(shown.value).toBe("a" + "b".repeat(50))
    content.value += "c"
    expect(shown.value).toBe("a" + "b".repeat(50))
    vi.advanceTimersByTime(STREAM_PACE_MS)
    expect(shown.value.endsWith("c")).toBe(true)
  })

  it("lets the first words after a pause through at once", () => {
    vi.advanceTimersByTime(1000)
    content.value += "b"
    vi.advanceTimersByTime(0)
    expect(shown.value).toBe("ab")
  })

  it("shows the whole text at once when the stream ends", () => {
    content.value = "ab"
    streaming.value = false
    expect(shown.value).toBe("ab")
    vi.advanceTimersByTime(STREAM_PACE_MS * 2)
    expect(shown.value).toBe("ab")
    content.value = "settled edit"
    expect(shown.value).toBe("settled edit")
  })

  it("holds a hidden page still and catches up once when it is shown", () => {
    setHidden(true)
    for (let i = 0; i < 200; i += 1) content.value += "x"
    vi.advanceTimersByTime(STREAM_PACE_MS * 50)
    expect(shown.value).toBe("a")
    expect(vi.getTimerCount()).toBe(0)
    setHidden(false)
    expect(shown.value).toBe("a" + "x".repeat(200))
  })

  it("does not skip the end of a stream that finishes while hidden", () => {
    content.value += "1"
    setHidden(true)
    vi.advanceTimersByTime(STREAM_PACE_MS)
    expect(shown.value).toBe("a")
    content.value += "2"
    streaming.value = false
    expect(shown.value).toBe("a12")
  })
})

it("draws nothing of a conversation behind another tab, and all of it once it stands in front", () => {
  vi.useFakeTimers()
  const behind = ref(false)
  const answers = [ref("a"), ref("")]
  const shown = []
  const row = (content) =>
    shown.push(
      usePacedContent(
        () => content.value,
        () => true,
      ),
    )
  const app = createApp({ render: () => null })
  app.provide(BEHIND_TAB, behind)
  app.runWithContext(() => {
    row(answers[0])
    behind.value = true
    // An answer that begins there.
    row(answers[1])
  })
  for (const answer of answers) answer.value += "bc"
  vi.advanceTimersByTime(5000)
  expect(shown.map((one) => one.value)).toEqual(["a", ""])
  behind.value = false
  expect(shown.map((one) => one.value)).toEqual(["abc", "bc"])
  vi.useRealTimers()
})
