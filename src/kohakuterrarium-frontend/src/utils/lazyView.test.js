import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { h } from "vue"

const page = (view) => mount({ render: () => h("div", h(view)) })
const text = (word) => ({ default: { render: () => h("p", word) } })

const { partFailed } = vi.hoisted(() => ({ partFailed: vi.fn() }))
vi.mock("@/utils/pageVersion/pageVersion", () => ({ partFailed }))
vi.mock("@/components/chrome/update/MissingPart.vue", () => ({
  default: { template: "<p>missing</p>", render: () => "missing" },
}))

let lazy
beforeEach(async () => {
  vi.resetModules()
  partFailed.mockReset().mockResolvedValue(false)
  lazy = await import("./lazyView")
  vi.stubGlobal("requestIdleCallback", (run) => setTimeout(run, 0))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  delete navigator.connection
})

describe("lazy views", () => {
  it("loads a view when it is drawn", async () => {
    const loader = vi.fn(async () => text("chat"))
    const view = lazy.lazyView(loader)
    expect(loader).not.toHaveBeenCalled()
    const shown = page(view)
    await flushPromises()
    expect(shown.text()).toBe("chat")
  })

  it("draws a loaded view at once", async () => {
    const view = lazy.lazyView(async () => text("chat"))
    await lazy.loadView(view)
    expect(page(view).text()).toBe("chat")
  })

  it("tries again when a load fails", async () => {
    vi.useFakeTimers()
    const loader = vi
      .fn()
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValue(text("chat"))
    const shown = page(lazy.lazyView(loader))
    await vi.advanceTimersByTimeAsync(1500)
    expect(shown.text()).toBe("chat")
    expect(loader).toHaveBeenCalledTimes(2)
  })

  it("says that a part is missing when every try failed", async () => {
    vi.useFakeTimers()
    const loader = vi.fn().mockRejectedValue(new Error("offline"))
    const shown = page(lazy.lazyView(loader))
    await vi.advanceTimersByTimeAsync(1500)
    expect(shown.text()).toBe("")
    await vi.advanceTimersByTimeAsync(10000)
    expect(shown.text()).toBe("missing")
    expect(loader).toHaveBeenCalledTimes(4)
  })

  it("says so at once when the server has another build", async () => {
    partFailed.mockResolvedValue(true)
    const loader = vi.fn().mockRejectedValue(new Error("404"))
    const shown = page(lazy.lazyView(loader))
    await flushPromises()
    expect(shown.text()).toBe("missing")
    expect(loader).toHaveBeenCalledTimes(1)
  })

  it("takes a component that is not lazy as loaded", async () => {
    await expect(lazy.loadView({ render: () => null })).resolves.toBeUndefined()
    await expect(lazy.loadView(undefined)).resolves.toBeUndefined()
  })
})

describe("prefetch", () => {
  it("loads the views one at a time, except those left for when they are needed", async () => {
    const order = []
    let running = 0
    const loader = (name) => async () => {
      expect(++running).toBe(1)
      await new Promise((resolve) => setTimeout(resolve, 5))
      running--
      order.push(name)
      return text(name)
    }
    lazy.lazyView(loader("chat"))
    lazy.lazyView(loader("terminal"), { prefetch: false })
    lazy.lazyView(loader("old shell"), { prefetch: () => false })
    lazy.lazyView(loader("panel"), { prefetch: () => true })
    lazy.lazyView(loader("settings"))
    await lazy.prefetchViews()
    expect(order).toEqual(["chat", "panel", "settings"])
  })

  it("loads nothing ahead when the browser asks to save data", async () => {
    Object.defineProperty(navigator, "connection", {
      configurable: true,
      value: { saveData: true },
    })
    const loader = vi.fn(async () => text("chat"))
    lazy.lazyView(loader)
    await lazy.prefetchViews()
    expect(loader).not.toHaveBeenCalled()
  })
})
