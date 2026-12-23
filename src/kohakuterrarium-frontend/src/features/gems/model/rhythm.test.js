import { expect, it } from "vitest"

import { RHYTHMS, WAKES, costOf, roughly } from "@/features/gems/model/rhythm"

it("computes a day from the price of the model", () => {
  // look: (45k * 1.25 * 4 + 3 * 42.5k * 0.2 + 0.8k * 20) / 1M = 0.2665
  // work: (65k * 1.25 * 4 + 10 * 52.5k * 0.2 + 4k * 20) / 1M = 0.51
  // job:  (85k * 1.25 * 4 + 40 * 50k * 0.2 + 15k * 20) / 1M = 1.125
  expect(costOf("patrol", "claude/claude-opus-5-6")).toBeCloseTo(3 * 0.2665 + 0.51 + 0.5 * 1.125)
  expect(costOf("day", "claude-opus-5-6")).toBeCloseTo(2 * 0.2665 + 3 * 0.51 + 2 * 1.125)
  const [patrol, day, steady] = RHYTHMS.map((kind) => costOf(kind, "claude-opus-5-6"))
  expect(patrol < day && day < steady).toBe(true)
  expect(costOf("day", "claude-haiku-5-5")).toBeLessThan(costOf("day", "claude-sonnet-5-6") / 10)
})

it("knows no price for a model it does not know, only how often the Gem wakes", () => {
  for (const model of ["", undefined, "local/some-model"]) expect(costOf("day", model)).toBeNull()
  expect(WAKES).toEqual({ patrol: 4, day: 5, steady: 12 })
})

it("rounds a guess as a guess", () => {
  expect([12.4, 4.313, 0.0812].map(roughly)).toEqual(["12", "4.3", "0.08"])
})
