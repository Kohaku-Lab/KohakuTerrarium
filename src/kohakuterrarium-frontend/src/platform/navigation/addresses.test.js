import { createMemoryHistory, createRouter } from "vue-router"
import { expect, it } from "vitest"

import { ADDRESSES, isRetired } from "./addresses"

it("matches any address and draws nothing for it", async () => {
  const router = createRouter({ history: createMemoryHistory(), routes: ADDRESSES })
  for (const path of ["/", "/some/where?tab=trace"]) {
    await router.push(path)
    expect(router.currentRoute.value.matched).toHaveLength(1)
    expect(router.currentRoute.value.fullPath).toBe(path)
  }
  expect(ADDRESSES[0].component.render()).toBe(null)
})

it("knows the addresses of older versions by their whole first part", () => {
  expect(["/instances/a", "/editor/a", "/detached/a--chat", "/settings"].every(isRetired)).toBe(
    true,
  )
  expect(["/", "/newer", "/settingsx"].some(isRetired)).toBe(false)
})
