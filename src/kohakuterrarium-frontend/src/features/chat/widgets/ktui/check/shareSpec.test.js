// @vitest-environment node
import { describe, expect, it } from "vitest"

import { shareSpec } from "./shareSpec.js"

describe("shareSpec", () => {
  it("keeps unchanged subtrees and replaces only the changed path", () => {
    const previous = {
      root: {
        type: "stack",
        children: [
          { type: "text", value: "a" },
          { type: "text", value: "b" },
        ],
      },
      state: { n: 1 },
    }
    const next = JSON.parse(JSON.stringify(previous))
    next.root.children.push({ type: "text", value: "c" })
    const out = shareSpec(previous, next)

    expect(out).toEqual(next)
    expect(out).not.toBe(previous)
    expect(out.state).toBe(previous.state)
    expect(out.root).not.toBe(previous.root)
    expect(out.root.children[0]).toBe(previous.root.children[0])
    expect(out.root.children[1]).toBe(previous.root.children[1])
  })

  it("returns the previous object when nothing changed", () => {
    const previous = { a: [1, { b: 2 }] }
    expect(shareSpec(previous, JSON.parse(JSON.stringify(previous)))).toBe(previous)
  })

  it("never reuses a node whose content changed, including key removal and type changes", () => {
    const previous = { a: { x: 1, y: 2 }, list: [1, 2], v: { k: 1 } }
    const next = { a: { x: 1 }, list: { 0: 1, 1: 2 }, v: { k: 2 } }
    const out = shareSpec(previous, next)
    expect(out).toEqual(next)
    expect(out.a).not.toBe(previous.a)
    expect(Array.isArray(out.list)).toBe(false)
    expect(out.v.k).toBe(2)
  })

  it("treats a first spec and primitives as new", () => {
    const next = { a: 1 }
    expect(shareSpec(null, next)).toBe(next)
    expect(shareSpec({ a: 1 }, 5)).toBe(5)
  })
})
