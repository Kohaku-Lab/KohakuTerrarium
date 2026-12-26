// @vitest-environment node
import { expect, it } from "vitest"

import { canBeUsual, chooseUsual, usualOption } from "./usualOption"
import { deserializeGroups } from "./variationModel"

const groupOf = (options) => deserializeGroups({ knob: options })[0]
const fieldsOf = (more) => ({
  temperature: null,
  reasoning_effort: "",
  service_tier: "",
  extra_body: "{}",
  ...more,
})
const EFFORT = groupOf({
  low: { "extra_body.output_config.effort": "low" },
  high: { "extra_body.output_config.effort": "high" },
})
const THINKING = groupOf({
  off: { "extra_body.thinking.type": "disabled" },
  long: { "extra_body.thinking.type": "enabled", "extra_body.thinking.budget_tokens": 32000 },
})
const SPEED = groupOf({ normal: {}, fast: { service_tier: "priority" } })

it.each([
  ["a nested value", EFFORT, "high", { output_config: { effort: "high" } }, ""],
  ["several values", THINKING, "long", { thinking: { type: "enabled", budget_tokens: 32000 } }, ""],
  ["a field of its own", SPEED, "fast", {}, "priority"],
])("keeps an option in the fields and takes it out again: %s", (_, group, name, body, tier) => {
  const other = { store: false }
  const fields = fieldsOf({ extra_body: JSON.stringify(other) })
  chooseUsual(fields, group, name)
  expect(JSON.parse(fields.extra_body)).toEqual({ ...other, ...body })
  expect(fields.service_tier).toBe(tier)
  expect(usualOption(fields, group)).toBe(name)
  chooseUsual(fields, group, "")
  expect(JSON.parse(fields.extra_body)).toEqual(other)
  expect(fields.service_tier).toBe("")
})

it("changes from an option with more values to one with fewer without leaving any", () => {
  const fields = fieldsOf()
  chooseUsual(fields, THINKING, "long")
  chooseUsual(fields, THINKING, "off")
  expect(JSON.parse(fields.extra_body)).toEqual({ thinking: { type: "disabled" } })
})

it("names no option for values that belong to none, and the empty one for an option that sets nothing", () => {
  const own = fieldsOf({ extra_body: '{"output_config":{"effort":"extreme"}}' })
  expect(usualOption(own, EFFORT)).toBeNull()
  expect(usualOption(fieldsOf(), EFFORT)).toBe("")
  expect(usualOption(fieldsOf(), SPEED)).toBe("normal")
})

it("offers no usual option for a group that sets something no saved model has", () => {
  expect([EFFORT, SPEED].every(canBeUsual)).toBe(true)
  expect(canBeUsual(groupOf({ long: { max_context: 1000000 } }))).toBe(false)
  expect(canBeUsual(groupOf({ only: {} }))).toBe(false)
})
