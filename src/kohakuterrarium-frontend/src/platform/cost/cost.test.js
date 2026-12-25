import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import CostAmount from "@/platform/cost/CostAmount.vue"
import CostShort from "@/platform/cost/CostShort.vue"
import { costIn, noCost, sumCosts } from "@/platform/cost/cost"

beforeEach(() => setActivePinia(createPinia()))

const cost = (fields) => ({ ...noCost(), ...fields })
const said = (fields) =>
  mount(CostAmount, { props: { cost: cost(fields) } })
    .findAll("span span")
    .map((line) => line.text())

it("reads a cost, and counts tokens without one as tokens of an unknown price", () => {
  expect(costIn({ cost_usd: 0.5, covered_usd: null })).toEqual(cost({ cost_usd: 0.5 }))
  expect(costIn({ prompt_tokens: 3 }, 12)).toEqual(cost({ unpriced_tokens: 12 }))
  // A saved row whose price was not known then, and one that cost nothing.
  expect(costIn({ cost_usd: null, covered_usd: 0 }, 12)).toEqual(cost({ unpriced_tokens: 12 }))
  expect(costIn({ cost_usd: 0 }, 12)).toEqual(noCost())
  expect(costIn(undefined)).toEqual(noCost())
  expect(sumCosts([{ cost_usd: 1, unpriced_tokens: 2 }, undefined, { cost_usd: 0.5 }])).toEqual(
    cost({ cost_usd: 1.5, unpriced_tokens: 2 }),
  )
})

it("says the amount to pay, the subscription with its API price in small, and what is unknown", () => {
  expect(said({ cost_usd: 0.25 })).toEqual(["$0.2500"])
  expect(said({})).toEqual(["$0.0000"])
  expect(said({ cost_usd: 2, covered_usd: 2, covered_tokens: 9 })).toEqual([
    "Part of your subscription",
    "$2.0000 if paid by API",
  ])
  expect(said({ unpriced_tokens: 1500 })).toEqual(["Price unknown"])
  expect(said({ covered_tokens: 9, unpriced_tokens: 9 })).toEqual([
    "Part of your subscription",
    "No known price for 9 tokens",
  ])
  expect(said({ cost_usd: 0.5, covered_tokens: 9 })).toEqual([
    "$0.5000",
    "Subscription: used too, API price unknown",
  ])
  expect(said({ cost_usd: 2.5, covered_usd: 2, covered_tokens: 9, unpriced_tokens: 1500 })).toEqual(
    ["$0.5000", "Subscription: $2.0000 if paid by API", "No known price for 1.5K tokens"],
  )
})

it("says how many pictures and videos were made, who pays them, and which have no price", () => {
  expect(said({ cost_usd: 1.3, pictures: 40 })).toEqual(["$1.3000", "40 pictures"])
  expect(
    said({ cost_usd: 0.6, covered_usd: 0.6, covered_media: 3, pictures: 1, videos: 2 }),
  ).toEqual(["Part of your subscription", "1 picture", "2 videos", "$0.6000 if paid by API"])
  expect(said({ pictures: 1, unpriced_media: 1 })).toEqual(["Price unknown", "1 picture"])
  expect(said({ cost_usd: 1, videos: 2, unpriced_media: 1 }).at(-1)).toBe(
    "No known price for 1 picture or video",
  )
})

it("shows nothing to pay when adding fractions leaves a remainder", () => {
  expect(said({ cost_usd: 0.1 + 0.2, covered_usd: 0.3, covered_tokens: 5 })[0]).toBe(
    "Part of your subscription",
  )
})

it("keeps a table cell short and explains it on hover", () => {
  const cell = (record) => mount(CostShort, { props: { record } })
  expect(cell({ cost_usd: 0.1234 }).text()).toBe("$0.123")
  const covered = cell({ cost_usd: 2, covered_usd: 2, covered_tokens: 5 })
  expect([covered.text(), covered.attributes("title")]).toEqual([
    "$2.000",
    "Part of your subscription · $2.000 if paid by API",
  ])
  expect(covered.classes()).toContain("opacity-60")
  // Only a part of it is covered: the rest is to pay, so it is no pale number.
  const both = cell({ cost_usd: 3, covered_usd: 2, covered_tokens: 5 })
  expect([both.text(), both.attributes("title")]).toEqual([
    "$3.000",
    "$1.000 · Subscription: $2.000 if paid by API",
  ])
  expect(both.classes()).not.toContain("opacity-60")
  const unknown = cell({ cost_usd: null, unpriced_tokens: 5 })
  expect([unknown.text(), unknown.attributes("title")]).toEqual(["—", "Price unknown"])
})
