import { describe, expect, it } from "vitest"
import { _collectBranchMetadata, _prepareReplayEvents } from "@/features/chat/store/chat"
import { branchPathPairs, pathMatcher, pathMatches, recordSameThing } from "./replayRecords"

/** A path that counts how often its pairs are read. */
function countedPath(length, reads) {
  const pairs = Array.from({ length }, (_, i) => [i + 1, 1])
  return new Proxy(pairs, {
    get(target, key, receiver) {
      if (typeof key === "string" && /^\d+$/.test(key)) reads.count += 1
      return Reflect.get(target, key, receiver)
    },
  })
}

describe("branchPathPairs", () => {
  it("keeps well-formed pairs in order and drops the rest", () => {
    expect(branchPathPairs([[1, 1], [2], null, "x", [3, "1"], [4, 2], [5, 1, 1]])).toEqual([
      [1, 1],
      [4, 2],
    ])
    expect(branchPathPairs(null)).toEqual([])
    expect(branchPathPairs("path")).toEqual([])
  })

  it("shares one list between neighbours with equal paths only", () => {
    const first = branchPathPairs([
      [1, 1],
      [2, 1],
    ])
    expect(
      branchPathPairs([
        [1, 1],
        [2, 1],
      ]),
    ).toBe(first)
    const other = branchPathPairs([
      [1, 1],
      [2, 2],
    ])
    expect(other).toEqual([
      [1, 1],
      [2, 2],
    ])
    expect(branchPathPairs([[1, 1]])).toEqual([[1, 1]])
  })
})

describe("pathMatcher", () => {
  it("answers as pathMatches does for every turn", () => {
    const selected = new Map([
      [1, 1],
      [2, 2],
    ])
    const matches = pathMatcher(selected)
    const paths = [[], [[1, 1]], [[1, 2]], [[2, 1]], [[3, 9]], [[1, 1], [2, 1]]] // prettier-ignore
    for (let round = 0; round < 2; round++) {
      for (const path of paths) {
        for (const turn of [1, 2, 3, 4]) {
          expect(matches(path, turn)).toBe(pathMatches(path, selected, turn))
        }
      }
    }
  })

  it("reads only the last pair of a path that is the one before and one more turn", () => {
    const branches = Array.from({ length: 40 }, (_, i) => [i + 1, i % 3 ? 1 : 2])
    const reads = { count: 0 }
    const counted = (length) =>
      new Proxy(branches.slice(0, length), {
        get(target, key) {
          if (typeof key === "string" && /^\d+$/.test(key)) reads.count += 1
          return Reflect.get(target, key)
        },
      })
    const paths = branches.map((_, i) => branchPathPairs(counted(i)))
    const aside = branchPathPairs([...branches.slice(0, 20), [21, 7]])
    const selected = new Map()
    const matches = pathMatcher(selected)
    reads.count = 0
    branches.forEach(([turn, branch], i) => {
      expect(matches(paths[i], turn)).toBe(true)
      selected.set(turn, branch)
    })
    expect(matches(aside, 40)).toBe(false)
    expect(reads.count).toBeLessThan(3 * branches.length)
  })
})

describe("recordSameThing", () => {
  const event = { type: "text", content: "a", event_id: 1, ts: 1, args: { x: [1, { y: 2 }] } }

  it("ignores the row's own fields and the order of keys", () => {
    const copy = { args: { x: [1, { y: 2 }] }, ts: 9, event_id: 2, content: "a", type: "text" }
    expect(recordSameThing(event, copy)).toBe(true)
  })

  it.each([
    ["a scalar", { ...event, content: "b" }],
    ["a nested value", { ...event, args: { x: [1, { y: 3 }] } }],
    ["an added key", { ...event, extra: undefined }],
    ["a scalar for an object", { ...event, args: "x" }],
  ])("sees a difference in %s", (_what, other) => {
    expect(recordSameThing(event, other)).toBe(false)
    expect(recordSameThing(other, event)).toBe(false)
  })
})

describe("replaying a long history again", () => {
  it("does not walk the branch paths of events it has read before", () => {
    const reads = { count: 0 }
    const event = (id) => ({
      type: "text",
      content: `t${id}`,
      event_id: id,
      turn_index: 101,
      branch_id: 1,
      parent_branch_path: countedPath(100, reads),
    })
    const loaded = Array.from({ length: 50 }, (_, i) => event(i + 100))
    const first = _prepareReplayEvents(loaded)
    expect(first.events).toHaveLength(50)
    reads.count = 0
    const older = event(99)
    const { branchMetadata } = _prepareReplayEvents([older, ...loaded])
    expect(branchMetadata.liveIds.size).toBe(51)
    // Only the added event's path of 100 pairs is new: a few walks of it, not one for each event.
    expect(reads.count).toBeLessThanOrEqual(500)
  })

  it("derives the path of untagged events per turn and still sees a new branch", () => {
    const row = (event_id, turn_index, branch_id) => ({
      type: "text",
      content: String(event_id),
      event_id,
      turn_index,
      branch_id,
    })
    const events = [row(1, 1, 1), row(2, 2, 1), row(3, 2, 1), row(4, 1, 2), row(5, 2, 2)]
    const { byTurn, liveIds } = _collectBranchMetadata(events, { 1: 1 })
    expect(byTurn.get(2).branches).toEqual([1])
    expect([...liveIds]).toEqual([1, 2, 3])
    expect([..._collectBranchMetadata(events).liveIds]).toEqual([4, 5])
  })
})
