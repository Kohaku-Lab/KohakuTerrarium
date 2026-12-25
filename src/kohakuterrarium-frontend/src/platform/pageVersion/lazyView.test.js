import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { h } from "vue"

const page = (view) => mount({ render: () => h("div", h(view)) })
const text = (word) => ({ default: { render: () => h("p", word) } })

const { partFailed, loadAllTexts, loadLaterTexts } = vi.hoisted(() => ({
  partFailed: vi.fn(),
  loadAllTexts: vi.fn(async () => {}),
  loadLaterTexts: vi.fn(),
}))
vi.mock("@/platform/i18n/locales", () => ({ loadAllTexts, loadLaterTexts, messages: { en: {} } }))
vi.mock("@/platform/pageVersion/pageVersion", () => ({ partFailed }))
vi.mock("@/platform/pageVersion/MissingPart.vue", () => ({
  default: { template: "<p>missing</p>", render: () => "missing" },
}))
vi.mock("@/platform/pageVersion/LoadingPart.vue", () => ({
  default: { render: () => "loading" },
}))

let lazy
beforeEach(async () => {
  vi.resetModules()
  partFailed.mockReset().mockResolvedValue(false)
  loadLaterTexts.mockReset().mockResolvedValue()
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

  it("draws a view once its texts are here, and a part of the first screen without them", async () => {
    let arrive
    loadLaterTexts.mockReturnValue(new Promise((resolve) => (arrive = resolve)))
    const late = page(lazy.lazyView(async () => text("settings")))
    const early = page(lazy.lazyView(async () => text("lab"), { early: true }))
    await flushPromises()
    expect([late.text(), early.text()]).toEqual(["", "lab"])
    arrive()
    await flushPromises()
    expect(late.text()).toBe("settings")
  })

  it("draws nothing in place of a quiet view that cannot load", async () => {
    partFailed.mockResolvedValue(true)
    const broken = () => Promise.reject(new Error("gone"))
    const loud = page(lazy.lazyView(broken))
    const quiet = page(lazy.lazyView(broken, { quiet: true }))
    await flushPromises()
    expect(loud.text()).toBe("missing")
    expect(quiet.text()).toBe("")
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
    expect(shown.text()).toBe("loading")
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

  it("shows that a slow view loads, and nothing for a quick one", async () => {
    vi.useFakeTimers()
    const after = (ms) => () => new Promise((resolve) => setTimeout(resolve, ms, text("chat")))
    const quick = page(lazy.lazyView(after(400)))
    const slow = page(lazy.lazyView(after(2000)))
    await vi.advanceTimersByTimeAsync(300)
    expect([quick.text(), slow.text()]).toEqual(["", ""])
    await vi.advanceTimersByTimeAsync(400)
    expect([quick.text(), slow.text()]).toEqual(["chat", "loading"])
    await vi.advanceTimersByTimeAsync(1500)
    expect(slow.text()).toBe("chat")
  })

  it("draws the view's own frame while it loads and when it is missing, left as the view is", async () => {
    vi.useFakeTimers()
    const Frame = {
      props: ["name", "depth"],
      emits: ["close", "back"],
      template: `<section><b @click="$emit('back')">{{ name }} {{ depth }}</b><slot /></section>`,
    }
    const loader = vi.fn().mockRejectedValue(new Error("offline"))
    const view = lazy.lazyView(loader, { frame: Frame, frameProps: { name: "folder", depth: 2 } })
    const onBack = vi.fn()
    const shown = mount({ render: () => h("div", h(view, { payload: { id: 1 }, onBack })) })
    await vi.advanceTimersByTimeAsync(700)
    expect(shown.text()).toBe("folder 2loading")
    await shown.find("b").trigger("click")
    expect(onBack).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(10000)
    expect(shown.text()).toBe("folder 2missing")
    expect(shown.html()).not.toContain("payload")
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

  it("leaves the line to a view that is opened meanwhile", async () => {
    const order = []
    let shown
    const loader = (name, then) => async () => {
      order.push(`${name} asked for`)
      await new Promise((resolve) => setTimeout(resolve, 5))
      order.push(`${name} here`)
      then?.()
      return text(name)
    }
    const session = lazy.lazyView(loader("session"), { prefetch: false })
    lazy.lazyView(loader("library", () => (shown = page(session))))
    lazy.lazyView(loader("settings"))
    await lazy.prefetchViews()
    expect(shown.text()).toBe("session")
    expect(order.slice(2)).toEqual([
      "session asked for",
      "session here",
      "settings asked for",
      "settings here",
    ])
  })

  it("begins with what people open first, and leaves the line to what the page asks its server", async () => {
    vi.useFakeTimers()
    const { requestBegins } = await import("@/platform/api/lineUse")
    const order = []
    const loader = (name) => async () => (order.push(name), text(name))
    lazy.lazyView(loader("settings"))
    lazy.lazyView(loader("session"), { next: true })
    const ends = requestBegins()
    const loaded = lazy.prefetchViews()
    await vi.advanceTimersByTimeAsync(20000)
    expect(order).toEqual(["session"])
    ends()
    await vi.advanceTimersByTimeAsync(2000)
    await loaded
    expect(order).toEqual(["session", "settings"])
  })

  it("waits for the first list, but not for one that does not come", async () => {
    vi.useFakeTimers()
    const { awaitFirstList, firstListArrived } = await import("./firstList")
    const loader = vi.fn(async () => text("rows"))
    awaitFirstList()
    const shown = page(lazy.lazyView(loader, { beside: true }))
    await vi.advanceTimersByTimeAsync(1000)
    expect(loader).not.toHaveBeenCalled()
    firstListArrived()
    await vi.advanceTimersByTimeAsync(0)
    expect(shown.text()).toBe("rows")
    awaitFirstList()
    const late = page(lazy.lazyView(loader, { beside: true }))
    await vi.advanceTimersByTimeAsync(5000)
    expect(late.text()).toBe("rows")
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
