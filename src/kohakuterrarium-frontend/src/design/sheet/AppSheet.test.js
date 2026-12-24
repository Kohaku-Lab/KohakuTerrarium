import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"

import AppSheet from "./AppSheet.vue"

const wait = (ms = 40) => new Promise((resolve) => setTimeout(resolve, ms))
let w

function open(props = {}) {
  w = mount(AppSheet, {
    attachTo: document.body,
    props: { title: "T", ...props },
    slots: { default: "<p>body</p>" },
    global: { stubs: { teleport: true } },
  })
  return w
}

async function pull(by, { ms = 1000, end = "pointerup", on = "[data-test='sheet-handle']" } = {}) {
  const at = w.find(on)
  const fire = (type, clientY, timeStamp) => {
    const event = new MouseEvent(type, { clientY, bubbles: true })
    Object.defineProperties(event, { pointerId: { value: 1 }, timeStamp: { value: timeStamp } })
    at.element.dispatchEvent(event)
  }
  fire("pointerdown", 100, 0)
  fire("pointermove", 100 + by, ms)
  await w.vm.$nextTick()
  const shown = w.find("[data-test='sheet-card']").element.style.transform
  fire(end, 100 + by, ms)
  await w.vm.$nextTick()
  return shown
}

beforeEach(() => setActivePinia(createPinia()))
afterEach(async () => {
  w.unmount()
  await wait()
  _resetTouchHistoryForTests()
})

describe("AppSheet", () => {
  it("closes from the backdrop, the close button, Esc and Back", async () => {
    open()
    await wait()
    expect(w.text()).toContain("body")
    expect(w.find("[data-test='sheet-back']").exists()).toBe(false)
    await w.find("[data-test='sheet-backdrop']").trigger("click")
    await w.find("[data-test='sheet-close']").trigger("click")
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
    window.history.back()
    await wait()
    const closes = w.emitted("close")
    expect(closes).toHaveLength(4)
    w.unmount()
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
    expect(closes).toHaveLength(4)
  })

  it("opened from another sheet, goes back to it with the arrow or Back and closes both with the cross", async () => {
    open({ depth: 2 })
    await wait()
    expect(window.history.state.ktDepth).toBe(2)
    await w.find("[data-test='sheet-back']").trigger("click")
    window.history.back()
    await wait()
    expect(w.emitted("back")).toHaveLength(2)
    expect(w.emitted("close")).toBeUndefined()
    await w.find("[data-test='sheet-close']").trigger("click")
    expect(w.emitted("close")).toHaveLength(1)
  })

  it("follows a pull and closes when it was far or fast enough", async () => {
    open()
    expect(await pull(40)).toBe("translateY(40px)")
    expect(w.emitted("close")).toBeUndefined()
    expect(w.find("[data-test='sheet-card']").element.style.transform).toBe("")
    await pull(150)
    await pull(50, { ms: 50 })
    expect(w.emitted("close")).toHaveLength(2)
  })

  it("does not close on an upward or interrupted pull, or one that starts on a button", async () => {
    open()
    expect(await pull(-80)).toBe("")
    await pull(150, { end: "pointercancel" })
    await pull(150, { on: "[data-test='sheet-close']" })
    expect(w.emitted("close")).toBeUndefined()
  })
})
