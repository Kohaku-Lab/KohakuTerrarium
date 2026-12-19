import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { effectScope, ref } from "vue"

import { STREAM_PACE_MAX_MS, STREAM_PACE_MS, usePacedContent } from "./pacedContent.js"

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

  it("waits longer between catch-ups after one that was slow to draw", async () => {
    let clock = 0
    const now = vi.spyOn(performance, "now").mockImplementation(() => clock)
    try {
      content.value += "b"
      vi.advanceTimersByTime(STREAM_PACE_MS)
      // Drawing that catch-up took 100ms, so the next one waits four times that.
      clock += 100
      await Promise.resolve()
      content.value += "c"
      vi.advanceTimersByTime(399)
      expect(shown.value).toBe("ab")
      vi.advanceTimersByTime(1)
      expect(shown.value).toBe("abc")
      // A draw of several seconds is still followed within the cap.
      clock += 5000
      await Promise.resolve()
      content.value += "d"
      vi.advanceTimersByTime(STREAM_PACE_MAX_MS)
      expect(shown.value).toBe("abcd")
    } finally {
      now.mockRestore()
    }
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

  it("stops its timer and listener with the owning scope", () => {
    content.value += "z"
    scope.stop()
    vi.advanceTimersByTime(STREAM_PACE_MS * 2)
    expect(shown.value).toBe("a")
    expect(vi.getTimerCount()).toBe(0)
  })
})
