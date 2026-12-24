import { describe as suite, expect, it } from "vitest"

import { everyText, excerpt } from "./describe"

const t = (key, values) => (values ? `${values.n} ${key}` : key)

suite("the words for a creature", () => {
  it.each([
    [1, "raise.every.second"],
    [90, "90 raise.every.seconds"],
    [60, "raise.every.minute"],
    [5400, "90 raise.every.minutes"],
    [7200, "2 raise.every.hours"],
    [86400, "raise.every.day"],
    [0, ""],
    ["soon", ""],
  ])("tells %s seconds in the largest unit that fits", (seconds, words) => {
    expect(everyText(seconds, t)).toBe(words)
  })

  it.each([
    [
      "headings and marks",
      "# Role\n\nYou **read** `mail`.\n- One line each.",
      "You read mail. One line each.",
    ],
    [
      "code and template lines",
      "Do it.\n```yaml\na: 1\n```\n{% if x %}{{ y }}{% endif %}",
      "Do it.",
    ],
    ["a fence that never closes", "Do it.\n```\nrest", "Do it."],
    ["nothing", null, ""],
  ])("reads a prompt without %s", (_what, prompt, words) => {
    expect(excerpt(prompt)).toBe(words)
  })

  it("cuts a long prompt between two words", () => {
    expect(excerpt("alpha beta gamma", 12)).toBe("alpha beta…")
  })
})
