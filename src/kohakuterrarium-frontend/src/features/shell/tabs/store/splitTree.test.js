import { describe, expect, it } from "vitest"

import { findLeafPath, splitLeaf, pruneLeaf, setRatioAt, treeLeavesValid } from "./splitTree.js"

const leaf = (id) => ({ type: "leaf", id })
const hsplit = (ratio, l, r) => ({
  type: "split",
  direction: "horizontal",
  ratio,
  children: [l, r],
})
const vsplit = (ratio, t, b) => ({ type: "split", direction: "vertical", ratio, children: [t, b] })

describe("splitTree — walk / order / path", () => {
  it("findLeafPath returns child-index path, or null when absent", () => {
    const tree = hsplit(50, leaf("a"), vsplit(50, leaf("b"), leaf("c")))
    expect(findLeafPath(tree, "a")).toEqual([0])
    expect(findLeafPath(tree, "b")).toEqual([1, 0])
    expect(findLeafPath(tree, "c")).toEqual([1, 1])
    expect(findLeafPath(tree, "nope")).toBeNull()
    expect(findLeafPath(leaf("a"), "a")).toEqual([])
  })
})

describe("splitTree — splitLeaf", () => {
  it("splits a nested leaf, leaving siblings intact", () => {
    const tree = hsplit(60, leaf("a"), leaf("b"))
    const next = splitLeaf(tree, "b", "vertical", "after", "c")
    expect(next).toEqual(hsplit(60, leaf("a"), vsplit(50, leaf("b"), leaf("c"))))
  })

  it("does not mutate the input tree (immutable)", () => {
    const tree = leaf("a")
    splitLeaf(tree, "a", "horizontal", "after", "b")
    expect(tree).toEqual(leaf("a"))
  })
})

describe("splitTree — pruneLeaf", () => {
  it("collapses correctly in a deep tree", () => {
    const tree = hsplit(50, leaf("a"), vsplit(50, leaf("b"), leaf("c")))
    // remove b → the vsplit collapses to leaf c, parent keeps a | c
    expect(pruneLeaf(tree, "b")).toEqual(hsplit(50, leaf("a"), leaf("c")))
  })
})

describe("splitTree — setRatioAt (in place)", () => {
  it("sets a nested ratio and clamps to 10..90", () => {
    const tree = hsplit(50, leaf("a"), vsplit(50, leaf("b"), leaf("c")))
    setRatioAt(tree, [1], 5)
    expect(tree.children[1].ratio).toBe(10)
    setRatioAt(tree, [1], 999)
    expect(tree.children[1].ratio).toBe(90)
  })
})

describe("splitTree — helpers", () => {
  it("treeLeavesValid checks membership (Set or array)", () => {
    const tree = hsplit(50, leaf("a"), leaf("b"))
    expect(treeLeavesValid(tree, new Set(["a", "b"]))).toBe(true)
    expect(treeLeavesValid(tree, ["a", "b", "c"])).toBe(true)
    expect(treeLeavesValid(tree, new Set(["a"]))).toBe(false)
    expect(treeLeavesValid(tree, [])).toBe(false)
  })
})
