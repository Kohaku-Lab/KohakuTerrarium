// @vitest-environment node
import { describe, expect, it, vi } from "vitest"

import { sideGrip } from "@/design/split/gripKeys"

function press(grip, key, modifiers = {}) {
  const el = {}
  const event = { key, target: el, currentTarget: el, ...modifiers }
  Object.assign(event, { preventDefault: vi.fn(), stopPropagation: vi.fn() })
  grip.onKeydown(event)
}

describe("a grip moved by the keys", () => {
  it.each([
    ["right", "ArrowRight", 200, 216],
    ["right", "ArrowLeft", 200, 184],
    ["left", "ArrowLeft", 200, 216],
    ["left", "ArrowRight", 200, 184],
    ["down", "ArrowDown", 200, 216],
    ["down", "ArrowRight", 200, 200],
    ["right", "ArrowRight", 395, 400],
    ["right", "ArrowLeft", 105, 100],
    ["left", "Home", 200, 100],
    ["left", "End", 200, 400],
    ["left", "Enter", 330, 200],
  ])("grows to the %s: %s takes %i to %i", (grows, key, from, to) => {
    let now = from
    const set = (size) => (now = size)
    press(sideGrip({ now, min: 100, max: 400, grows, set, reset: () => set(200) }), key)
    expect(now).toBe(to)
  })

  it("leaves a key with Ctrl to the app", () => {
    const set = vi.fn()
    const grip = sideGrip({ now: 200, min: 100, max: 400, set, reset: set })
    press(grip, "ArrowRight", { ctrlKey: true })
    expect(set).not.toHaveBeenCalled()
  })
})
