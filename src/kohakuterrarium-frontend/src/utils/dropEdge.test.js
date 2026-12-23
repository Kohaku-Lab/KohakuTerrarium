import { describe, expect, it } from "vitest"

import { edgeOf } from "./dropEdge.js"

describe("edgeOf — 25% threshold detection", () => {
  const rect = { left: 0, top: 0, width: 100, height: 100 }

  it("returns center for the middle 50% region", () => {
    expect(edgeOf(rect, 50, 50)).toBe("center")
    expect(edgeOf(rect, 30, 30)).toBe("center")
    expect(edgeOf(rect, 70, 70)).toBe("center")
  })

  it("returns 'left' when x < 25%", () => {
    expect(edgeOf(rect, 20, 50)).toBe("left")
    expect(edgeOf(rect, 0, 50)).toBe("left")
  })

  it("returns 'right' when x > 75%", () => {
    expect(edgeOf(rect, 80, 50)).toBe("right")
  })

  it("returns 'top' when y < 25% and x in central column", () => {
    expect(edgeOf(rect, 50, 10)).toBe("top")
  })

  it("returns 'bottom' when y > 75% and x in central column", () => {
    expect(edgeOf(rect, 50, 90)).toBe("bottom")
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

  it("returns null for a zero-size rect", () => {
    expect(edgeOf({ left: 0, top: 0, width: 0, height: 100 }, 0, 50)).toBeNull()
  })
})
