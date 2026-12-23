import { expect, it } from "vitest"

import { RHYTHMS, WAKES, costOf, roughly } from "@/features/gems/model/rhythm"

const opus = { input: 4, cached: 0.2, cache_write: 5, output: 20 }

it("computes a day from the price of the model", () => {
  // look: (45k * 5 + 3 * 42.5k * 0.2 + 0.8k * 20) / 1M = 0.2665
  // work: (65k * 5 + 10 * 52.5k * 0.2 + 4k * 20) / 1M = 0.51
  // job:  (85k * 5 + 40 * 50k * 0.2 + 15k * 20) / 1M = 1.125
  expect(costOf("patrol", opus)).toBeCloseTo(3 * 0.2665 + 0.51 + 0.5 * 1.125)
  expect(costOf("day", opus)).toBeCloseTo(2 * 0.2665 + 3 * 0.51 + 2 * 1.125)
  const [patrol, day, steady] = RHYTHMS.map((kind) => costOf(kind, opus))
  expect(patrol < day && day < steady).toBe(true)
})

it("takes the plain input rate where a maker has no other", () => {
  const plain = { input: 1, cached: null, cache_write: null, output: 0 }
  expect(costOf("day", plain)).toBeCloseTo(costOf("day", { ...plain, cached: 1, cache_write: 1 }))
})

it("computes nothing without a price, only how often the Gem wakes", () => {
  for (const price of [null, undefined]) expect(costOf("day", price)).toBeNull()
  expect(WAKES).toEqual({ patrol: 4, day: 5, steady: 12 })
})

it("rounds a guess as a guess", () => {
  expect([12.4, 4.313, 0.0812].map(roughly)).toEqual(["12", "4.3", "0.08"])
})
