import { createMemoryHistory, createRouter, createWebHistory } from "vue-router"
import { expect, it, vi } from "vitest"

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

it("writes nothing into the history of a page that is hidden, for which Edge shows its window", () => {
  const history = createWebHistory()
  window.history.replaceState({ mine: 1 }, "")
  const hidden = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden")
  document.dispatchEvent(new Event("visibilitychange"))
  expect(window.history.state).toEqual({ mine: 1 })
  hidden.mockRestore()
  history.destroy()
})

it("knows the addresses of older versions by their whole first part", () => {
  expect(["/instances/a", "/editor/a", "/detached/a--chat", "/settings"].every(isRetired)).toBe(
    true,
  )
  expect(["/", "/newer", "/settingsx"].some(isRetired)).toBe(false)
})
