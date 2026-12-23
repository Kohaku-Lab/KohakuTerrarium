import { reactive } from "vue"
import { afterEach, describe, expect, it, vi } from "vitest"

import { pathSegments, repairSpec } from "./repair.js"
import { validateSpec } from "./validate.js"

const stack = (children) => ({ type: "stack", children })

describe("pathSegments", () => {
  it("splits dotted paths with list indexes", () => {
    expect(pathSegments("root.children[0].children[12].tone")).toEqual([
      "root",
      "children",
      0,
      "children",
      12,
      "tone",
    ])
    expect(pathSegments("computed.total")).toEqual(["computed", "total"])
  })
})

describe("repairSpec", () => {
  it("drops a bad optional prop deep in the tree and keeps everything else", () => {
    const spec = {
      root: stack([
        stack([
          { type: "text", value: "a" },
          stack([
            { type: "text", value: "b" },
            { type: "text", value: "c" },
            { type: "badge", value: "x", tone: "error" },
          ]),
        ]),
      ]),
    }
    expect(validateSpec(spec)).not.toEqual([])
    const { spec: fixed, skipped, fatal } = repairSpec(spec)
    expect(fatal).toEqual([])
    expect(validateSpec(fixed)).toEqual([])
    const badge = fixed.root.children[0].children[1].children[2]
    expect(badge).toEqual({ type: "badge", value: "x" })
    expect(skipped).toEqual([
      [
        "root.children[0].children[1].children[2].tone",
        "must be one of neutral, info, tip, success, warning, danger",
      ],
    ])
    expect(spec.root.children[0].children[1].children[2].tone).toBe("error")
  })

  it("replaces an unknown component with a placeholder and keeps its siblings", () => {
    const { spec, skipped, fatal } = repairSpec({
      root: stack([
        { type: "text", value: "keep" },
        { type: "sparkles", value: 1 },
      ]),
    })
    expect(fatal).toEqual([])
    expect(spec.root.children[0]).toEqual({ type: "text", value: "keep" })
    expect(spec.root.children[1].type).toBe("callout")
    expect(spec.root.children[1].value).toContain("unknown component 'sparkles'")
    expect(skipped.length).toBe(1)
    expect(validateSpec(spec)).toEqual([])
  })

  it("replaces a node whose required prop is invalid", () => {
    const { spec, fatal } = repairSpec({
      root: stack([
        { type: "progress", value: [1, 2] },
        { type: "text", value: "after" },
      ]),
    })
    expect(fatal).toEqual([])
    expect(spec.root.children[0].type).toBe("callout")
    expect(spec.root.children[1]).toEqual({ type: "text", value: "after" })
  })

  it("keeps tabs valid by replacing a bad tab with a skipped tab", () => {
    const { spec, fatal } = repairSpec({
      root: {
        type: "tabs",
        children: [
          { type: "tab", label: "ok", children: [] },
          { type: "text", value: "not a tab" },
        ],
      },
    })
    expect(fatal).toEqual([])
    expect(spec.root.children[1].type).toBe("tab")
    expect(spec.root.children[1].children[0].type).toBe("callout")
    expect(validateSpec(spec)).toEqual([])
  })

  it("drops bad top-level parts and unknown props", () => {
    const { spec, skipped, fatal } = repairSpec({
      layout: "sideways",
      extra: 1,
      state: { __secret: 1, n: 0 },
      computed: { bad: "nope +" },
      root: { type: "text", value: "hi", glow: true },
    })
    expect(fatal).toEqual([])
    expect(spec.layout).toBeUndefined()
    expect(spec.extra).toBeUndefined()
    expect(spec.state).toEqual({ n: 0 })
    expect(spec.computed).toEqual({})
    expect(spec.root).toEqual({ type: "text", value: "hi" })
    expect(skipped.length).toBe(5)
    expect(validateSpec(spec)).toEqual([])
  })

  it("never makes a placeholder out of template text", () => {
    const { spec } = repairSpec({ root: stack([{ type: "badge", value: "{{ missing }}" }]) })
    expect(validateSpec(spec)).toEqual([])
    expect(spec.root.children[0].value).not.toContain("{{")
  })

  afterEach(() => vi.unstubAllGlobals())

  it("repairs a reactive spec where structuredClone is missing, without touching it", () => {
    vi.stubGlobal("structuredClone", undefined)
    const spec = reactive({ root: stack([{ type: "badge", value: "x", tone: "error" }]) })
    const { spec: fixed, fatal } = repairSpec(spec)
    expect(fatal).toEqual([])
    expect(fixed.root.children[0]).toEqual({ type: "badge", value: "x" })
    expect(spec.root.children[0].tone).toBe("error")
  })

  it("is fatal only when the root itself cannot be drawn", () => {
    expect(repairSpec({ title: "x" }).fatal).toEqual([["root", "is required"]])
    expect(repairSpec({ root: { type: "sparkles" } }).fatal.length).toBe(1)
    expect(repairSpec({ root: { type: "stack" } }).fatal).toEqual([
      ["root.children", "is required"],
    ])
    expect(repairSpec(null).fatal.length).toBe(1)
  })
})
