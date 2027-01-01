// @vitest-environment node
import { describe, expect, it } from "vitest"

import {
  bindLocalCommandResultContexts,
  buildLocalCommandResultMessage,
  captureLocalCommandResultContext,
  commandResultViewKey,
  inOrderGiven,
  isLocalAnswer,
  loggedAnswer,
  mergeLocalCommandResults,
  normalizeCommandResultBranchSelection,
  registerLocalCommandResultContext,
} from "./commandResults.js"

function commandResult(branchSelection, overrides = {}) {
  const { context: contextOverrides, ...messageOverrides } = overrides
  return buildLocalCommandResultMessage({
    id: "command-1",
    commandText: "/goal list",
    response: { output: "Goals" },
    context: {
      branchSelection,
      anchorIndex: 1,
      dispatchSeq: 1,
      ...contextOverrides,
    },
    timestamp: "2026-07-29T00:00:00.000Z",
    ...messageOverrides,
  })
}

describe("local chat command results", () => {
  it("normalizes default-latest metadata independently of raw branch-view shape", () => {
    const resolvedDefault = new Map([
      [2, 3],
      [1, 2],
    ])
    const resolvedExplicit = { 1: 2, 2: 3 }

    expect(normalizeCommandResultBranchSelection(resolvedDefault)).toEqual([
      [1, 2],
      [2, 3],
    ])
    expect(commandResultViewKey(resolvedDefault)).toBe(commandResultViewKey(resolvedExplicit))
  })

  it("hides a result on a sibling branch but keeps it on descendants of its dispatch view", () => {
    const canonical = [{ id: "user-1", role: "user", content: "before" }]
    const result = commandResult([[1, 1]])

    expect(mergeLocalCommandResults(canonical, [result], new Map([[1, 2]]))).toEqual(canonical)
    expect(
      mergeLocalCommandResults(
        canonical,
        [result],
        new Map([
          [1, 1],
          [2, 4],
        ]),
      ).map((message) => message.role),
    ).toEqual(["user", "command_result"])
  })

  it("falls back to the saved per-view or global anchor when a boundary disappears", () => {
    const result = commandResult([], {
      context: {
        beforeMessageId: "removed",
        beforeEventId: "c_removed",
      },
    })
    const canonical = [
      { id: "one", role: "user", content: "one" },
      { id: "two", role: "user", content: "two" },
      { id: "three", role: "user", content: "three" },
    ]

    expect(
      mergeLocalCommandResults(canonical, [result], new Map()).map((message) => message.id),
    ).toEqual(["one", "command-1", "two", "three"])
  })

  it("keeps an answer in its turn while the loaded part of a long conversation moves on", () => {
    const turns = (first, last) =>
      Array.from({ length: last - first + 1 }, (_, i) => [
        { id: `u${first + i}`, role: "user", turnIndex: first + i },
        { id: `a${first + i}`, role: "assistant", turnIndex: first + i },
      ]).flat()
    const view = (last) => new Map(turns(1, last).map((row) => [row.turnIndex, 1]))
    const given = (rows) => {
      const context = captureLocalCommandResultContext(rows, true, view(40))
      return commandResult(null, { context: { dispatchSeq: 1, ...context } })
    }
    const order = (rows, result, last) =>
      mergeLocalCommandResults(rows, [result], view(last)).map((row) => row.id)

    const idle = given(turns(1, 40))
    const sent = [...turns(1, 40), { id: "c_new", role: "user" }]
    const running = given(sent)
    for (const last of [41, 42, 45]) {
      const rows = turns(last - 9, last)
      for (const [result, before] of [
        [idle, "a40"],
        [running, "a41"],
      ]) {
        const shown = order(rows, result, last)
        expect(shown[shown.indexOf("command-1") - 1]).toBe(before)
      }
    }
    expect(order(turns(50, 60), idle, 60)).not.toContain("command-1")
    expect(order(turns(39, 60), idle, 60)[4]).toBe("command-1")
  })

  it("shows an answer once when the log tells it too, in the row that was there", () => {
    const local = commandResult(null, { response: { output: "Goals", answer_id: "a1" } })
    const other = commandResult(null, { id: "command-2", response: { output: "Later" } })
    const evt = { type: "activity:command_result", command: "/goal list", detail: "Goals" }
    const logged = loggedAnswer({ ...evt, answer_id: "a1" }, "cmd_7")
    const rows = [{ role: "user", id: "u1" }, logged, { role: "user", id: "u2" }]
    const merged = mergeLocalCommandResults(rows, [local, other])
    expect(merged.map((row) => row.id)).toEqual(["u1", "command-2", "command-1", "u2"])
    expect(merged.filter(isLocalAnswer).map((row) => row.id)).toEqual(["command-2"])
    expect(loggedAnswer({ ...evt, type: "activity:command_error" }, "cmd_8")).toMatchObject({
      content: "",
      error: "Goals",
    })
  })

  it("puts a logged answer before what its command did", () => {
    const events = [
      { type: "text", ts: 10 },
      { type: "compact_start", ts: 21 },
      { type: "activity:command_result", ts: 22, given_at: 20 },
      { type: "compact_complete", ts: 30 },
    ]
    expect(inOrderGiven(events).map((evt) => evt.ts)).toEqual([10, 22, 21, 30])
  })

  it("binds a pending context only to a later user message on its dispatch branch", () => {
    const context = registerLocalCommandResultContext(
      { branchSelection: [[1, 1]], anchorIndex: null },
      1,
    )
    const result = commandResult([[1, 1]], {
      context: { anchorIndex: null },
    })

    bindLocalCommandResultContexts(
      [context],
      [result],
      { id: "sibling", eventId: "c_sibling" },
      new Map([[1, 2]]),
    )
    expect(context.beforeEventId).toBeNull()
    expect(result._beforeEventId).toBeNull()

    bindLocalCommandResultContexts(
      [context],
      [result],
      { id: "dispatch", eventId: "c_dispatch" },
      new Map([[1, 1]]),
    )
    expect(context.beforeEventId).toBe("c_dispatch")
    expect(result._beforeEventId).toBe("c_dispatch")
  })
})
