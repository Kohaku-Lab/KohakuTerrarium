import { describe, expect, it } from "vitest"

import {
  bareModelName,
  creatureNames,
  defaultTarget,
  errorText,
  formatTokens,
  modelId,
} from "./settingsModel"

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

describe("models", () => {
  it("builds provider/name ids and strips provider and variations", () => {
    expect(modelId({ provider: "openai", name: "gpt-4o" })).toBe("openai/gpt-4o")
    expect(modelId({ login_provider: "codex", name: "x" })).toBe("codex/x")
    expect(bareModelName("anthropic/claude-opus-4-6@thinking=high")).toBe("claude-opus-4-6")
  })

  it("formats tokens and errors", () => {
    expect(formatTokens(0)).toBe("0")
    expect(formatTokens(1500)).toBe("1.5K")
    expect(formatTokens(2_500_000)).toBe("2.5M")
    expect(errorText({ response: { data: { detail: "nope" } } })).toBe("nope")
    expect(errorText(new Error("boom"))).toBe("boom")
  })
})
