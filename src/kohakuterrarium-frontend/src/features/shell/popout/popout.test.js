import { describe, expect, it } from "vitest"

import { ghostTransition } from "@/features/shell/popout/popout"

describe("ghostTransition", () => {
  it("ghosts on entry, clears on leave and swaps when another window takes over", () => {
    expect(ghostTransition(null, "scope-a")).toEqual([["scope-a", true]])
    expect(ghostTransition("scope-a", null)).toEqual([["scope-a", false]])
    expect(ghostTransition("scope-a", "scope-a")).toEqual([])
    expect(ghostTransition(null, null)).toEqual([])
    expect(ghostTransition("scope-a", "scope-b")).toEqual([
      ["scope-a", false],
      ["scope-b", true],
    ])
  })
})
