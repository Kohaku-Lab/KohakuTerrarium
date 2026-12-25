import { describe, expect, it } from "vitest"

import { withBranchPaths } from "@/platform/api/historyPagePaths"

describe("withBranchPaths", () => {
  it("rebuilds every path from the one before it and shares it between events", () => {
    const page = withBranchPaths({
      events: [
        { type: "user_message", parent_branch_path_ref: 0 },
        { type: "text", parent_branch_path_ref: 1 },
        { type: "text", parent_branch_path_ref: 1 },
        { type: "text", parent_branch_path_ref: 2 },
        { type: "compact_start" },
      ],
      history_page: {
        stream: "events",
        branch_paths: [
          [0, [[1, 1]]],
          [
            1,
            [
              [2, 1],
              [3, 1],
            ],
          ],
          [2, [[3, 2]]],
        ],
      },
    })
    const path = (...pairs) => ({ parent_branch_path: pairs })
    expect(page.events).toEqual([
      { type: "user_message", ...path([1, 1]) },
      { type: "text", ...path([1, 1], [2, 1], [3, 1]) },
      { type: "text", ...path([1, 1], [2, 1], [3, 1]) },
      { type: "text", ...path([1, 1], [2, 1], [3, 2]) },
      { type: "compact_start" },
    ])
    expect(page.events[1].parent_branch_path).toBe(page.events[2].parent_branch_path)
    expect(page.history_page).toEqual({ stream: "events" })
  })

  // Every turn reads the end of the history again; with pairs of its own for each
  // earlier turn, a long conversation would grow by its whole length each time.
  it("shares the pairs of earlier turns with the pages read before", () => {
    const pageUpTo = (turn) =>
      withBranchPaths({
        events: [{ parent_branch_path_ref: 0 }],
        history_page: { branch_paths: [[0, Array.from({ length: turn }, (_, i) => [i + 1, 1])]] },
      }).events[0].parent_branch_path
    const first = pageUpTo(500)
    const next = pageUpTo(501)
    expect(next).toHaveLength(501)
    expect(next.filter((pair) => !first.includes(pair))).toEqual([[501, 1]])
  })

  it("returns a page of a server that sends full paths unchanged", () => {
    const page = { events: [{ parent_branch_path: [[1, 1]] }], history_page: { stream: "events" } }
    expect(withBranchPaths(page)).toBe(page)
    expect(withBranchPaths(undefined)).toBeUndefined()
  })
})
