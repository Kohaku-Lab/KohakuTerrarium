import { describe as suite, expect, it } from "vitest"

import { describe, everyText, excerpt } from "./describe"
import { withDraft } from "./draft"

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
    [{ daily_at: "09:00" }, "09:00 raise.at.daily"],
    // What YAML makes of 9:05 without quotes.
    [{ options: { daily_at: 545 } }, "09:05 raise.at.daily"],
    [{ hourly_at: 0 }, "0 raise.at.hourly"],
    [{ every_minutes: 120 }, "2 raise.every.hours"],
    [{ daily_at: "09:00", days: ["thu", "mon"] }, "09:00 raise.at.daysAt"],
    [{ hourly_at: 5, options: { days: "5, 31" } }, "raise.at.daysEvery"],
  ])("tells when a schedule of %o wakes it", (time, words) => {
    const draft = { triggers: [{ type: "schedule", prompt: "Look.", ...time }] }
    const tell = (key, values) =>
      [values?.time ?? values?.n, key].filter((one) => one !== undefined).join(" ")
    const parts = describe({ config: draft, effective: withDraft({}, {}, draft), t: tell })
    const told = parts.find((one) => one.id === "wakes").lines
    expect(told).toEqual([{ label: words, text: "Look." }])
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

  it("says the name where a prompt has a place for it", () => {
    const facts = { config: { name: "Wren" }, prompt: "You are {{ agent_name }}, a bird.", t }
    expect(describe(facts).find((one) => one.id === "who").lead).toBe("You are Wren, a bird.")
  })

  it("cuts a long prompt between two words", () => {
    expect(excerpt("alpha beta gamma", 12)).toBe("alpha beta…")
  })
})
