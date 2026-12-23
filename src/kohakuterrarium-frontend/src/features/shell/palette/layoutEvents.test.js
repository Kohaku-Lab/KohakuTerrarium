import { expect, it, vi } from "vitest"

import { LAYOUT_EVENTS, fireModelConfigOpen, onLayoutEvent } from "./layoutEvents.js"

it("carries what was asked to the listener until it leaves", () => {
  const seen = vi.fn()
  const off = onLayoutEvent(LAYOUT_EVENTS.MODEL_CONFIG_OPEN, (event) => seen(event.detail))
  fireModelConfigOpen({ model: "m1" })
  off()
  fireModelConfigOpen({ model: "m2" })
  expect(seen.mock.calls).toEqual([[{ model: "m1" }]])
})
