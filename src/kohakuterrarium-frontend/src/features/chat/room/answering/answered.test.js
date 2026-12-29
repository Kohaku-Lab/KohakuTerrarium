import { afterEach, describe, expect, it } from "vitest"

import { answeredRow, chosenIn, isOtherVersion, quoteOfRow } from "./answered"

const user = (id, turnIndex, content, extra = {}) => ({
  id,
  role: "user",
  turnIndex,
  content,
  contentParts: null,
  ...extra,
})
const says = (content) => ({ type: "text", content })
const calls = (name) => ({ type: "tool", name })
const answer = (id, turnIndex, parts) => ({ id, role: "assistant", turnIndex, parts })

const PLAN = "## The plan\n\n- Move the **tests** first, then the old folder, then the rest"
const rows = [
  user("q1", 1, "Which way is the best one for the tests and the old folder?"),
  answer("a1", 1, [says("I look."), calls("read")]),
  answer("b1", 1, [calls("bash"), calls("bash"), says(PLAN)]),
  user("q2", 2, "Do it"),
  answer("a2", 2, [calls("bash"), calls("edit"), calls("bash")]),
  user("q3", 3, "", {
    contentParts: [{ type: "image_url", image_url: {}, meta: { source_name: "chart.png" } }],
    writtenBy: "Mei",
  }),
  answer("a3", 3, [says("Done.")]),
  user("q4", 4, "Do it"),
  answer("a4", 4, [says("Done.")]),
]
const at = (id) => rows.findIndex((row) => row.id === id)

describe("what an answer tells of a message", () => {
  it.each([
    [
      "b1",
      {
        by: "creature",
        turn: 1,
        text: "The plan Move the tests first, then the old folder, then the rest",
      },
    ],
    ["a2", { by: "creature", turn: 2, tools: ["bash ×2", "edit"], after: "Do it" }],
    ["a3", { by: "creature", turn: 3, text: "Done." }],
    ["q3", { by: "user", turn: 3, files: ["chart.png"], name: "Mei", after: "Do it" }],
    ["q1", { by: "user", turn: 1, text: rows[0].content }],
  ])("%s", (id, said) => {
    expect(quoteOfRow(rows, at(id))).toEqual({ target: "message", ...said })
  })

  it("is the part that was selected, or the words that are shown", () => {
    expect(quoteOfRow(rows, at("b1"), { chosen: "the tests" })).toMatchObject({
      text: "the tests",
      chosen: true,
    })
    expect(quoteOfRow(rows, at("q2"), { words: "/greet Ann" }).text).toBe("/greet Ann")
  })
})

describe("the message a quote tells of", () => {
  it.each(rows.map((row, index) => [row.id, index]).filter(([id]) => id !== "a1"))(
    "%s is found again",
    (id, index) => {
      expect(answeredRow(rows, quoteOfRow(rows, index))?.id).toBe(id)
    },
  )

  const quote = (more) => ({ by: "creature", ...more })
  it.each([
    ["by its words where turns have no number", quote({ text: "Done." }), "a4"],
    ["the last of the turn when its words changed", quote({ turn: 1, text: "gone" }), "b1"],
    ["where the turn begins when it is not answered", quote({ turn: 9, text: "x" }), "q9"],
    ["nothing when the turn is gone", quote({ turn: 7, text: "Done." }), undefined],
  ])("is %s", (_, said, id) => {
    expect(answeredRow([...rows, user("q9", 9, "And now?")], said)?.id).toBe(id)
  })

  it.each([
    ["its own words", "Move the tests", 2, false],
    ["the words of another version", "Leave the tests", 2, true],
    ["words that are gone, of one version only", "Leave the tests", 1, false],
  ])("is known for %s", (_, text, assistantBranchCount, other) => {
    const shown = rows.with(at("b1"), { ...rows[at("b1")], assistantBranchCount })
    expect(isOtherVersion(shown, shown[at("b1")], { turn: 1, text })).toBe(other)
  })

  it("is not settled while the beginning of its turn is still to be read", () => {
    const some = rows.slice(at("b1"))
    const said = quote({ turn: 1, text: "I look." })
    expect(answeredRow(some, said, true)).toBe(null)
    expect(answeredRow(some, said, false).id).toBe("b1")
  })
})

describe("the selected text", () => {
  afterEach(() => window.getSelection().removeAllRanges())

  it("counts only inside the message", () => {
    document.body.innerHTML =
      '<div data-message-key="b1"><p>Move the tests</p></div><div data-message-key="q2"><p>Do it</p></div>'
    const [first, second] = [...document.querySelectorAll("p")].map((one) => one.firstChild)
    const select = (from, start, to, end) =>
      window.getSelection().setBaseAndExtent(from, start, to, end)
    select(first, 5, first, 14)
    expect(chosenIn([{ id: "b1" }])).toBe("the tests")
    expect(chosenIn([{ id: "q2" }])).toBe("")
    select(first, 5, second, 2)
    expect(chosenIn([{ id: "b1" }])).toBe("")
    select(first, 5, second.parentElement, 0)
    expect(chosenIn([{ id: "b1" }])).toBe("the tests")
  })
})
