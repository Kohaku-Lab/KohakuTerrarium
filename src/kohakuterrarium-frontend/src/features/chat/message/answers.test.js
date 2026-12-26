// @vitest-environment node
import { describe, expect, it } from "vitest"

import { answerText, beginsAnswer, endsAnswer } from "./answers"

const user = (text, more) => ({ role: "user", content: text, ...more })
const says = (text, turnIndex = 1) => ({
  role: "assistant",
  turnIndex,
  parts: [{ type: "text", content: text }],
})
const calls = (turnIndex = 1) => ({
  role: "assistant",
  turnIndex,
  parts: [{ type: "tool", name: "read", result: "secret" }],
})
const ends = (rows) => rows.map((row, i) => row.role !== "user" && endsAnswer(rows, i))

describe("beginsAnswer", () => {
  it("is true once per answer, on the first row that the creature wrote", () => {
    const failed = { role: "error", turnIndex: 1, content: "boom", isResponse: true }
    const empty = { role: "assistant", turnIndex: 1, parts: [] }
    const aside = user("and?", { injectedMidTurn: true })
    const rows = [user("a"), failed, empty, calls(), aside, says("done"), user("b"), says("yes", 2)]
    const at = rows.map((_, i) => i).filter((i) => beginsAnswer(rows, i))
    expect(at).toEqual([3, 7])
  })

  it("is true again for a turn that follows without a message of the user", () => {
    const rows = [user("a"), says("one", 1), { role: "bg_result" }, says("two", 2)]
    expect(beginsAnswer(rows, 3)).toBe(true)
  })
})

describe("endsAnswer", () => {
  it("is true once per answer, on its last row", () => {
    const rows = [user("a"), calls(), says("done"), user("b"), says("yes", 2)]
    expect(ends(rows)).toEqual([false, false, true, false, true])
  })

  it("does not end at a message the user sent while the answer was written", () => {
    const rows = [user("a"), says("one"), user("and?", { injectedMidTurn: true }), says("two")]
    expect(ends(rows)).toEqual([false, false, false, true])
  })

  it("keeps the buttons of a turn when another turn follows without a user message", () => {
    expect(ends([user("a"), says("one", 1), { role: "bg_result" }, says("two", 2)])[1]).toBe(true)
  })

  it("ends before an error that only follows the answer, and at one that is the answer", () => {
    const after = { role: "error", turnIndex: 1, content: "boom", isResponse: false }
    expect(ends([user("a"), says("one"), after])[1]).toBe(true)
    expect(ends([user("a"), calls(), { ...after, isResponse: true }]).slice(1)).toEqual([
      false,
      true,
    ])
  })

  it("does not count an empty row", () => {
    expect(ends([user("a"), says("one"), { role: "assistant", parts: [] }])[1]).toBe(true)
  })
})

describe("answerText", () => {
  it("joins what all rows of the answer say, without tool results", () => {
    const rows = [user("a"), says("Before.", 1), user("b"), says("One."), calls(), says("Two.")]
    expect(answerText(rows, 5)).toBe("One.\n\nTwo.")
  })

  it("stops at another turn", () => {
    expect(answerText([says("old", 1), { role: "bg_result" }, says("new", 2)], 2)).toBe("new")
  })
})
