import { flushPromises } from "@vue/test-utils"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, ref } from "vue"

const { getModelPrice } = vi.hoisted(() => ({ getModelPrice: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ settingsAPI: { getModelPrice } }))

import { clearModelPrices, useModelPrices } from "@/platform/cost/modelPrice"

let scope
beforeEach(() => {
  clearModelPrices()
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
