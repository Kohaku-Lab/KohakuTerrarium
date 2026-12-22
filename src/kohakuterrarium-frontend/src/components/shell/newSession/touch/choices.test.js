import { describe, expect, it } from "vitest"

import { folderChips, whoChips } from "./choices"

const paths = (chips) => chips.map((chip) => chip.configPath || chip.path)

describe("whom a new session can be given to", () => {
  const last = { kind: "terrarium", configPath: "@biome/terrariums/swe" }
  const starts = [
    { kind: "creature", configPath: "@biome/creatures/general", label: "general" },
    { ...last, label: "swe" },
  ]
  const catalog = [{ name: "first", path: "@x/creatures/first" }]

  it("begins with the last one started, each once, and leaves the catalog for a fresh install", () => {
    expect(paths(whoChips({ last, starts, catalog }))).toEqual([
      "@biome/terrariums/swe",
      "@biome/creatures/general",
    ])
    expect(whoChips({ last, starts })[0]).toMatchObject({ label: "swe", kind: "terrarium" })
    expect(whoChips({ catalog })).toEqual([
      { configPath: "@x/creatures/first", kind: "creature", label: "first" },
    ])
    expect(whoChips({})).toEqual([])
  })

  it("puts one picked elsewhere first, and does not move one that is there", () => {
    const picked = { kind: "creature", configPath: "/my/own" }
    expect(whoChips({ picked, last, starts })[0]).toMatchObject({ label: "own" })
    expect(paths(whoChips({ picked: starts[0], last, starts }))[0]).toBe(last.configPath)
  })
})

describe("where a new session can work", () => {
  const projects = [
    { name: "Docs", path: "/work/docs" },
    { name: "app", path: "/work/app" },
  ]

  it("offers the preset, then projects by name, at most four", () => {
    const chips = folderChips({ preset: "/work/app", projects })
    expect(chips.map((chip) => chip.label)).toEqual(["app", "Docs"])
    const many = [1, 2, 3, 4, 5].map((n) => ({ name: `p${n}`, path: `/p${n}` }))
    expect(folderChips({ picked: "/other", preset: "/p9", projects: many })).toHaveLength(4)
    expect(folderChips({})).toEqual([])
  })

  it("tells folders of the same name apart", () => {
    const chips = folderChips({ picked: "D:\\old\\app\\", preset: "/work/app", projects })
    expect(chips.map((chip) => chip.label)).toEqual(["old/app", "work/app", "Docs"])
  })
})
