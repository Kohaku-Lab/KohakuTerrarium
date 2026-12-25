import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import AppSheet from "@/design/sheet/AppSheet.vue"
import TouchPage from "@/features/phone/TouchPage.vue"

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
})
afterEach(() => vi.useRealTimers())

const tap = (at = {}) => window.dispatchEvent(new MouseEvent("pointerup", at))
const open = (view) => {
  const pressed = vi.fn()
  const wrapper = mount(view, {
    slots: { default: "<button data-test='inner' onclick='void 0'>x</button>" },
    global: { stubs: { teleport: true } },
  })
  wrapper.find("[data-test='inner']").element.addEventListener("click", pressed)
  return {
    wrapper,
    pressed,
    press: (at) => wrapper.find("[data-test='inner']").trigger("click", at),
  }
}

for (const [name, view] of Object.entries({ AppSheet, TouchPage })) {
  it(`${name} takes no click from the second half of the tap that opened it`, async () => {
    tap()
    const { pressed, press } = open(view)
    vi.advanceTimersByTime(200)
    await press()
    expect(pressed).not.toHaveBeenCalled()
    vi.advanceTimersByTime(400)
    await press()
    expect(pressed).toHaveBeenCalledOnce()
  })
}

it("does not close by the tap that opened it", async () => {
  tap()
  const { wrapper } = open(AppSheet)
  await wrapper.find("[data-test='sheet-backdrop']").trigger("click")
  expect(wrapper.emitted("close")).toBeUndefined()
})

it("takes no click from lifting the finger whose long press opened it", async () => {
  window.dispatchEvent(new Event("pointerdown"))
  vi.advanceTimersByTime(700)
  const { pressed, press } = open(AppSheet)
  vi.advanceTimersByTime(900)
  tap()
  await press()
  expect(pressed).not.toHaveBeenCalled()
  window.dispatchEvent(new Event("pointerdown"))
  tap()
  await press()
  expect(pressed).toHaveBeenCalledOnce()
})

it("takes clicks at once when no tap opened it", async () => {
  tap()
  vi.advanceTimersByTime(1000)
  const { pressed, press } = open(AppSheet)
  await press()
  expect(pressed).toHaveBeenCalledOnce()
})

it("takes a new tap at another place at once", async () => {
  tap({ clientX: 60, clientY: 40 })
  const { pressed, press } = open(TouchPage)
  vi.advanceTimersByTime(80)
  await press({ clientX: 70, clientY: 50 })
  expect(pressed).not.toHaveBeenCalled()
  await press({ clientX: 60, clientY: 300 })
  expect(pressed).toHaveBeenCalledOnce()
})
