// @vitest-environment node
import { describe, expect, it } from "vitest"

import { edgeOf } from "./dropEdge.js"

describe("edgeOf — 25% threshold detection", () => {
  const rect = { left: 0, top: 0, width: 100, height: 100 }

  it("returns center for the middle 50% region", () => {
    expect(edgeOf(rect, 50, 50)).toBe("center")
    expect(edgeOf(rect, 30, 30)).toBe("center")
    expect(edgeOf(rect, 70, 70)).toBe("center")
  })

  it("horizontal edge takes priority over vertical when both apply", () => {
    // Cursor in top-left corner: left & top both trigger. The
    // implementation prioritizes horizontal (left/right) → users
    // dragging side-to-side get a horizontal split.
    expect(edgeOf(rect, 10, 10)).toBe("left")
    expect(edgeOf(rect, 90, 10)).toBe("right")
  })

  it("returns null for cursor outside the rect", () => {
    expect(edgeOf(rect, -5, 50)).toBeNull()
    expect(edgeOf(rect, 50, -5)).toBeNull()
    expect(edgeOf(rect, 200, 50)).toBeNull()
  })
})
