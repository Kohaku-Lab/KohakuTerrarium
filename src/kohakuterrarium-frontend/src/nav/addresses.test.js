import { createMemoryHistory, createRouter } from "vue-router"
import { describe, expect, it, vi } from "vitest"

import { addressesOf } from "./addresses"

describe("addressesOf", () => {
  it("matches an address and its parts without loading a page", async () => {
    const page = vi.fn(() => Promise.resolve({ default: {} }))
    const router = createRouter({
      history: createMemoryHistory(),
      routes: addressesOf([
        { path: "/", name: "/", component: page },
        { path: "/editor", children: [{ path: ":id", name: "/editor/[id]", component: page }] },
      ]),
    })
    await router.push("/")
    expect(router.currentRoute.value.name).toBe("/")
    await router.push("/editor/alice")
    expect(router.currentRoute.value.params).toEqual({ id: "alice" })
    expect(page).not.toHaveBeenCalled()
  })
})
