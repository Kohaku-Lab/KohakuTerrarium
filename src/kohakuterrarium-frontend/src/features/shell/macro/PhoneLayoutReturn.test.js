import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import PhoneLayoutReturn from "./PhoneLayoutReturn.vue"
import { _resetDensityForTests, useDensity } from "@/platform/device/useDensity"

const width = window.innerWidth
function resize(w) {
  window.innerWidth = w
  window.dispatchEvent(new Event("resize"))
}

beforeEach(() => {
  setActivePinia(createPinia())
  _resetDensityForTests()
})
afterEach(() => {
  useDensity().setOverride("auto")
  resize(width)
})

const bar = (w) => w.find('[data-test="phone-layout-return"]')

describe("PhoneLayoutReturn", () => {
  it("takes a phone pinned to the desktop layout back in one tap", async () => {
    resize(390)
    const { setOverride, isCompact } = useDensity()
    setOverride("regular")
    const w = mount(PhoneLayoutReturn)
    expect(isCompact.value).toBe(false)
    await w.get("button").trigger("click")
    expect(isCompact.value).toBe(true)
    expect(bar(w).exists()).toBe(false)
  })

  it("is absent on a desktop, pinned or not, and on an unpinned phone", async () => {
    resize(1400)
    const w = mount(PhoneLayoutReturn)
    expect(bar(w).exists()).toBe(false)
    useDensity().setOverride("regular")
    await w.vm.$nextTick()
    expect(bar(w).exists()).toBe(false)
    useDensity().setOverride("auto")
    resize(390)
    await w.vm.$nextTick()
    expect(bar(w).exists()).toBe(false)
  })
})
