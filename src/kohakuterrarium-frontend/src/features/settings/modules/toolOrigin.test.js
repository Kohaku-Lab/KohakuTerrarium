// @vitest-environment node
import { describe, expect, it } from "vitest"

import { groupTools, isTogglableTool } from "./toolOrigin"

const tool = (name, kind, label, type = "tool") => ({
  type,
  name,
  enabled: true,
  origin: kind ? { kind, name: label, label } : undefined,
})

describe("tool origin presentation", () => {
  it("offers the switch only for live tools with a boolean state", () => {
    expect(isTogglableTool({ type: "tool", enabled: false }, true)).toBe(true)
    expect(isTogglableTool({ type: "native_tool", enabled: true }, true)).toBe(true)
    expect(isTogglableTool({ type: "tool", enabled: null }, true)).toBe(false)
    expect(isTogglableTool({ type: "tool", enabled: true }, false)).toBe(false)
    expect(isTogglableTool({ type: "plugin", enabled: true }, true)).toBe(false)
  })
})

describe("groupTools", () => {
  const modules = [
    tool("lab_query", "mcp", "mcp:lab"),
    tool("read", "builtin", "builtin"),
    tool("web", "builtin", "builtin", "native_tool"),
    tool("reviewer", "project", "project:.kt/subagents/reviewer.md", "subagent"),
    tool("show_app", "plugin", "plugin:ui.apps"),
    tool("mystery"),
    tool("lab_run", "mcp", "mcp:lab"),
  ]

  it("splits by type, sub-agents last, and drops empty groups", () => {
    const groups = groupTools(modules, { labels: { tool: "T", native_tool: "N", subagent: "S" } })
    expect(groups.map((g) => [g.id, g.label, g.items.length])).toEqual([
      ["tool", "T", 5],
      ["native_tool", "N", 1],
      ["subagent", "S", 1],
    ])
    expect(groupTools(modules.slice(0, 2)).map((g) => g.id)).toEqual(["tool"])
  })

  it("groups by origin label across types in kind order, unknown last", () => {
    const groups = groupTools(modules, { byOrigin: true })
    expect(groups.map((g) => g.id)).toEqual([
      "builtin",
      "project:.kt/subagents/reviewer.md",
      "plugin:ui.apps",
      "mcp:lab",
      "unknown",
    ])
    expect(groups[0].items.map((m) => m.name)).toEqual(["read", "web"])
    expect(groups[3].items.map((m) => m.name)).toEqual(["lab_query", "lab_run"])
    expect(groups[3].origin.kind).toBe("mcp")
    expect(groups[4].origin).toBeNull()
  })
})
