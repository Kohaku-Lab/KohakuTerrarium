import { mount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"
import { h, nextTick, ref } from "vue"

import { useNearView } from "./useNearView"

afterEach(() => vi.unstubAllGlobals())

function host(scroller) {
  return mount({
    setup() {
      const el = ref(null)
      const near = useNearView(el, scroller, { margin: 100 })
      return () => h("div", { ref: el }, String(near.value))
    },
  })
}

describe("useNearView", () => {
  it("follows the target in and out of the scroller once that exists, and stops with the component", async () => {
    const made = []
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback, options) {
          Object.assign(this, { callback, options, observe: vi.fn(), disconnect: vi.fn() })
          made.push(this)
        }
      },
    )
    const scroller = ref(null)
    const w = host(scroller)
    expect(made).toHaveLength(0)
    expect(w.text()).toBe("false")

    scroller.value = document.createElement("div")
    await nextTick()
    expect(made[0].options).toEqual({ root: scroller.value, rootMargin: "100px 0px" })
    expect(made[0].observe).toHaveBeenCalledWith(w.element)

    made[0].callback([{ isIntersecting: true }])
    await nextTick()
    expect(w.text()).toBe("true")
    made[0].callback([{ isIntersecting: true }, { isIntersecting: false }])
    await nextTick()
    expect(w.text()).toBe("false")

    w.unmount()
    expect(made[0].disconnect).toHaveBeenCalled()
  })

  it("counts everything as near where nothing can watch it", () => {
    vi.stubGlobal("IntersectionObserver", undefined)
    expect(host(ref(null)).text()).toBe("true")
  })
})
