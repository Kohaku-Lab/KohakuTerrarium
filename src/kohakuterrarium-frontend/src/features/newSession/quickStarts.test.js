import { describe, expect, it } from "vitest"

import { quickStarts } from "./quickStarts"

describe("quick starts", () => {
  it("offers each config once, newest first, up to the limit, and none of the tutorial", () => {
    const sessions = [
      { config_path: "@kt-biome/creatures/general", config_type: "agent" },
      { config_path: "" },
      { config_path: "C:\\kt\\practice\\.tutorial\\guide" },
      { config_path: "/home/u/.kohakuterrarium/practice/.tutorial/guide" },
      { config_path: "/home/u/recipes/deep_research/", config_type: "terrarium" },
      { config_path: "@kt-biome/creatures/general", config_type: "agent" },
      { config_path: "@kt-biome/creatures/swe" },
      { config_path: "@kt-biome/creatures/extra" },
    ]
    expect(quickStarts(sessions)).toEqual([
      { configPath: "@kt-biome/creatures/general", kind: "creature", label: "general" },
      { configPath: "/home/u/recipes/deep_research/", kind: "terrarium", label: "deep_research" },
      { configPath: "@kt-biome/creatures/swe", kind: "creature", label: "swe" },
    ])
    expect(quickStarts(sessions, 1)).toHaveLength(1)
    expect(quickStarts(null)).toEqual([])
  })

  it("offers a machine what ran there, and packages of this one, never a folder of another", () => {
    const sessions = [
      { config_path: "/desk/bay", on_node: "desk" },
      { config_path: "@desk-only/creatures/tern", node_id: "desk" },
      { config_path: "C:\\here\\kiln", node_id: "_host" },
      { config_path: "@kt-biome/creatures/general" },
    ]
    const paths = (node) => quickStarts(sessions, 4, node).map((start) => start.configPath)
    expect(paths("_host")).toEqual(["C:\\here\\kiln", "@kt-biome/creatures/general"])
    expect(paths("desk")).toEqual([
      "/desk/bay",
      "@desk-only/creatures/tern",
      "@kt-biome/creatures/general",
    ])
    expect(paths("shelf")).toEqual(["@kt-biome/creatures/general"])
  })
})
