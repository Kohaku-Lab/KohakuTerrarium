// @vitest-environment node
import { describe, expect, it } from "vitest"

import { roundsOf, stepsOf, withoutSteps } from "./rounds"

const user = (content, more) => ({ role: "user", content, ...more })
const says = (...parts) => ({ role: "assistant", parts })
const text = (content) => ({ type: "text", content })
const tool = (name, more) => ({ type: "tool", kind: "tool", name, ...more })

describe("rounds of a comparison", () => {
  it("puts a message written during an answer, and what stood before the first question, into its round", () => {
    const note = { role: "error", content: "no model" }
    const messages = [
      note,
      user("a"),
      says(text("1")),
      user("wait", { injectedMidTurn: true }),
      says(text("2")),
      user("b"),
    ]
    const rounds = roundsOf(messages)
    expect(rounds.map((one) => [one.question.content, one.rows.map((row) => row.index)])).toEqual([
      ["a", [0, 2, 3, 4]],
      ["b", []],
    ])
  })

  it("folds how an answer came about, and never what it consists of", () => {
    const picture = tool("draw", { resultParts: [{ type: "image_url", image_url: { url: "x" } }] })
    const failed = { role: "error", content: "broke" }
    const { rows } = roundsOf([
      user("a"),
      says({ type: "reasoning", text: "hm" }, tool("read"), text(" ")),
      says(tool("glob"), text("Two."), picture),
      failed,
    ])[0]
    expect(withoutSteps(rows).map(({ message }) => message.parts || message.role)).toEqual([
      [text("Two."), picture],
      "error",
    ])
    expect(stepsOf(rows).tools.map((one) => one.name)).toEqual(["read", "glob"])
    expect(stepsOf(rows).thought).toBe(true)
  })
})
