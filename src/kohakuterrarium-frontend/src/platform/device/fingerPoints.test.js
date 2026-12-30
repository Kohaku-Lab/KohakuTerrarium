import { afterEach, expect, it, vi } from "vitest"

import { installFingerPoints } from "./fingerPoints"

const root = document.documentElement
const point = (type, pointerType, buttons = 0) => {
  const event = Object.assign(new Event(type, { bubbles: true }), { pointerType, buttons })
  document.body.dispatchEvent(event)
  return root.hasAttribute("data-finger")
}

afterEach(() => {
  root.removeAttribute("data-finger")
  vi.unstubAllGlobals()
})

it.each([true, false])("knows a finger from a mouse, on a screen for fingers: %s", (byFinger) => {
  vi.stubGlobal("matchMedia", () => ({ matches: byFinger }))
  installFingerPoints()
  expect(root.hasAttribute("data-finger")).toBe(byFinger)
  expect(point("pointerdown", "touch")).toBe(true)
  // A finger that scrolls, and a pen that draws, are on the glass still.
  expect(point("pointermove", "touch")).toBe(true)
  expect(point("pointermove", "pen", 1)).toBe(true)
  expect(point("pointermove", "mouse")).toBe(false)
  expect(point("pointerdown", "mouse", 1)).toBe(false)
})
