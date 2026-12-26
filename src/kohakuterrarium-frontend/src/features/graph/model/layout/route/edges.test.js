// @vitest-environment node
import { describe, expect, it } from "vitest"

import { edgeBends } from "./edges"

const box = (x, y) => ({ x, y, width: 100, height: 40 })

describe("edge bends", () => {
  it("bows a wire away from the centre of the drawing", () => {
    const boxes = new Map([
      ["a", box(0, 0)],
      ["b", box(400, 0)],
      ["mid", box(200, 300)],
    ])
    const top = edgeBends([{ id: "w", kind: "wire", source: "a", target: "b" }], boxes).get("w")
    // a → b runs left to right; its left-hand normal points down, toward the centre, so it bows the other way.
    expect(top).toBeLessThan(0)
    const reversed = edgeBends([{ id: "w", kind: "wire", source: "b", target: "a" }], boxes).get(
      "w",
    )
    expect(reversed).toBeGreaterThan(0)
  })
})
