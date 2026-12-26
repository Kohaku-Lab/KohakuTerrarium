// @vitest-environment node
import { describe, expect, it } from "vitest"

import { creatureNames, defaultTarget } from "./settingsModel"

const instance = {
  creatures: [
    { name: "planner" },
    { name: "lead", is_root: true, is_privileged: true },
    { name: "critic" },
  ],
}

describe("settings targets", () => {
  it("orders the privileged creature first and ignores the literal name root", () => {
    expect(creatureNames(instance)).toEqual(["lead", "planner", "critic"])
    expect(creatureNames({ creatures: [{ name: "a" }, { name: "root" }] })).toEqual(["a", "root"])
    expect(creatureNames(null)).toEqual([])
  })

  it("starts on the open creature conversation (root tab = privileged node), else the first creature", () => {
    expect(defaultTarget(instance, "critic")).toBe("critic")
    expect(defaultTarget(instance, "root", "lead")).toBe("lead")
    expect(defaultTarget(instance, "ch:tasks")).toBe("lead")
    expect(defaultTarget(instance, "ghost")).toBe("lead")
    expect(defaultTarget({ creatures: [{ name: "solo" }] }, "root")).toBe("solo")
    expect(defaultTarget({ creatures: [] }, "root")).toBe(null)
  })
})
