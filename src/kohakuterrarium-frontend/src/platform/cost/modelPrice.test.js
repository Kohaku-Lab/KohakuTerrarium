import { flushPromises } from "@vue/test-utils"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, ref } from "vue"

const { getModelPrice } = vi.hoisted(() => ({ getModelPrice: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ settingsAPI: { getModelPrice } }))

import { _resetModelPricesForTests, useModelPrices } from "@/platform/cost/modelPrice"
import { outdateTables } from "@/platform/ws/serverChanges/tables"

let scope
beforeEach(() => {
  _resetModelPricesForTests()
  getModelPrice.mockReset().mockImplementation(async (model) => ({ model }))
  scope = effectScope()
})
afterEach(() => scope.stop())

it("asks once for each model that is shown", async () => {
  const shown = ref(["a", "", "b"])
  const priceOf = scope.run(() => useModelPrices(() => shown.value))
  expect(priceOf("a")).toBeUndefined()
  await flushPromises()
  expect(priceOf("a")).toEqual({ model: "a" })
  shown.value = ["b", "c"]
  await flushPromises()
  expect(getModelPrice.mock.calls.map(([model]) => model)).toEqual(["a", "b", "c"])
})

it("asks again after a failure when the model is shown the next time", async () => {
  getModelPrice.mockRejectedValueOnce(new Error("offline"))
  scope.run(() => useModelPrices(() => ["a"]))
  await flushPromises()
  const priceOf = scope.run(() => useModelPrices(() => ["a"]))
  await flushPromises()
  expect(priceOf("a")).toEqual({ model: "a" })
})

it("shows the price so far until a changed server has answered, and asks for shown ones only", async () => {
  const shown = ref(["a", "b"])
  const priceOf = scope.run(() => useModelPrices(() => shown.value))
  await flushPromises()
  shown.value = ["a"]
  await flushPromises()
  getModelPrice.mockClear().mockImplementation(async (model) => ({ model, now: true }))
  outdateTables()
  expect(priceOf("a")).toEqual({ model: "a" })
  await flushPromises()
  expect(priceOf("a")).toEqual({ model: "a", now: true })
  expect(getModelPrice.mock.calls).toEqual([["a"]])
  shown.value = ["a", "b"]
  await flushPromises()
  expect(priceOf("b")).toEqual({ model: "b", now: true })
})
