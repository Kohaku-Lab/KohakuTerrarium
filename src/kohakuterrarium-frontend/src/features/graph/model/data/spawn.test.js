import { describe, expect, it } from "vitest"

import { byGeneration, countTeams, fromOption, optionsFor } from "./spawn"

describe("spawn limits", () => {
  it("lists the generations as the server counts them", () => {
    expect(byGeneration(16, 0.5)).toEqual([16, 8, 4, 2, 1, 0])
    expect(byGeneration(10, 0.1)).toEqual([10, 1, 0])
    expect(byGeneration(5, 1)).toEqual([5, 5])
    expect(byGeneration(16, 0)).toEqual([16, 0])
    expect(byGeneration("unlimited", 0.5)).toEqual([])
  })

  it("offers the current number in its place", () => {
    expect(optionsFor([0, 4, 8], 5)).toEqual(["0", "4", "5", "8"])
    expect(optionsFor([0, 4], null)).toEqual(["0", "4"])
    expect(fromOption("0.25")).toBe(0.25)
  })

  it("counts a team with creatures that name each other as creators", () => {
    const pair = [
      { id: "a", parentId: "b", spawn: { limit: 1 } },
      { id: "b", parentId: "a", spawn: { limit: null } },
    ]
    countTeams(pair)
    expect(pair.map((c) => [c.below, c.full])).toEqual([
      [1, true],
      [1, false],
    ])
  })
})
