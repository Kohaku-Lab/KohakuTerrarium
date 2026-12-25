import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, reactive } from "vue"

import { useBackClose } from "./useBackClose"
import { _resetTouchHistoryForTests, leavePage } from "@/platform/navigation/touchHistory"

const wait = (ms = 40) => new Promise((resolve) => setTimeout(resolve, ms))
const depth = () => window.history.state?.ktDepth || 0

const Sheet = defineComponent({
  props: { name: String },
  emits: ["close"],
  setup(props, { emit }) {
    useBackClose(() => emit("close"))
    return () => h("div", { "data-sheet": props.name })
  },
})

let page
let wrapper

/** A page showing the sheets named in `page.open`; `page.stubborn` ones refuse to close. */
async function start() {
  page = reactive({ open: [], stubborn: [] })
  wrapper = mount(
    defineComponent({
      setup: () => () =>
        page.open.map((name) =>
          h(Sheet, {
            key: name,
            name,
            onClose: () => {
              if (!page.stubborn.includes(name)) page.open = page.open.filter((n) => n !== name)
            },
          }),
        ),
    }),
  )
}

async function back() {
  window.history.back()
  await wait()
}

beforeEach(async () => {
  window.history.pushState({ start: true }, "")
  await start()
})
afterEach(async () => {
  vi.useRealTimers()
  wrapper.unmount()
  await wait()
  _resetTouchHistoryForTests()
})

describe("useBackClose", () => {
  it("closes the top one first, then the one below, and stays on the page", async () => {
    page.open = ["drawer"]
    await wait()
    page.open = ["drawer", "dialog"]
    await wait()
    expect(depth()).toBe(2)
    await back()
    expect(page.open).toEqual(["drawer"])
    await back()
    expect(page.open).toEqual([])
    expect(window.history.state).toEqual({ start: true })
  })

  it("leaves no dead Back press behind when closed by its own button", async () => {
    page.open = ["sheet"]
    await wait()
    page.open = []
    await wait()
    expect(depth()).toBe(0)
    expect(window.history.state).toEqual({ start: true })
  })

  it("hands its entry to a sheet that replaces it", async () => {
    page.open = ["menu"]
    await wait()
    const entries = window.history.length
    page.open = ["model"]
    await wait()
    expect([depth(), window.history.length]).toEqual([1, entries])
    await back()
    expect(page.open).toEqual([])
  })

  it("keeps up when one opens while another's entry is being taken back", async () => {
    page.open = ["a"]
    await wait()
    page.open = []
    await nextTick()
    await wait(1)
    page.open = ["b"]
    await wait()
    expect(depth()).toBe(1)
    await back()
    expect(page.open).toEqual([])
    expect(depth()).toBe(0)
  })

  it("loads the page again only once the entry of a closed one is taken back", async () => {
    page.open = ["sheet"]
    await wait()
    page.open = []
    await nextTick()
    await wait(1)
    let loadedAt = null
    leavePage(() => (loadedAt = depth()))
    expect(loadedAt).toBe(null)
    await wait()
    expect(loadedAt).toBe(0)
  })

  it("takes nothing back while the page loads again, and does when it stays after all", async () => {
    page.open = ["sheet"]
    await wait()
    const { setTimeout: later } = globalThis
    const browser = () => new Promise((resolve) => later(resolve, 40))
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] })
    let loaded = false
    page.open = []
    leavePage(() => (loaded = true))
    expect(loaded).toBe(true)
    await nextTick()
    vi.advanceTimersByTime(1000)
    await browser()
    expect(depth()).toBe(1)
    vi.advanceTimersByTime(60_000)
    vi.useRealTimers()
    await browser()
    expect(depth()).toBe(0)
  })

  it("gives one that refuses to close its entry again", async () => {
    page.open = ["busy"]
    page.stubborn = ["busy"]
    await wait()
    await back()
    expect(page.open).toEqual(["busy"])
    expect(depth()).toBe(1)
    page.stubborn = []
    await back()
    expect(page.open).toEqual([])
  })

  it("does not reopen anything on Forward", async () => {
    page.open = ["sheet"]
    await wait()
    await back()
    window.history.forward()
    await wait(200)
    expect(page.open).toEqual([])
    expect(depth()).toBe(0)
  })

  it("keeps the state other code stored with the page", async () => {
    window.history.replaceState({ position: 7 }, "")
    page.open = ["sheet"]
    await wait()
    expect(window.history.state).toEqual({ position: 7, ktDepth: 1 })
  })
})
