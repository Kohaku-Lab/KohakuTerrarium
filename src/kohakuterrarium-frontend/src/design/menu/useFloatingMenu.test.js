import { enableAutoUnmount, mount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

import { buttonMenuAnchor, contextMenuAnchor, useFloatingMenu } from "./useFloatingMenu"

enableAutoUnmount(afterEach)
afterEach(() => {
  document.documentElement.style.zoom = ""
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const target = (rect) => ({ getBoundingClientRect: () => rect })

describe("menu anchors", () => {
  const currentTarget = target(new DOMRect(20, 12, 80, 20))

  it.each([
    [0, 10],
    [15, 0],
    [0, 0, 1],
    [0, 0, 0, "mouse"],
  ])("preserves pointer coordinates (%s, %s)", (x, y, detail, pointerType) => {
    expect(
      contextMenuAnchor({ clientX: x, clientY: y, detail, pointerType, currentTarget }),
    ).toEqual({ x, y })
  })

  it("anchors synthetic and nonfinite coordinates to a measurable target", () => {
    expect(contextMenuAnchor({ clientX: 0, clientY: 0, currentTarget })).toEqual({ x: 44, y: 32 })
    expect(
      contextMenuAnchor({
        clientX: Infinity,
        clientY: 15,
        currentTarget: target(new DOMRect(10, 5, 8, 20)),
      }),
    ).toEqual({ x: 14, y: 25 })
    expect(contextMenuAnchor({ currentTarget: target(new DOMRect(10, 5, 0, 20)) })).toEqual({
      x: 0,
      y: 0,
    })
    expect(contextMenuAnchor()).toEqual({ x: 0, y: 0 })
  })

  it("anchors to either button edge, or the pointer when the button has no layout", () => {
    const event = { currentTarget, clientX: 60, clientY: 16 }
    expect(buttonMenuAnchor(event)).toEqual({ x: 100, y: 36, flipY: 8, align: "end" })
    expect(buttonMenuAnchor(event, { align: "start", offset: 0 })).toEqual({
      x: 20,
      y: 32,
      flipY: 12,
      align: "start",
    })
    expect(buttonMenuAnchor({ ...event, currentTarget: target(new DOMRect()) })).toEqual({
      x: 60,
      y: 16,
      align: "end",
    })
  })
})

function mountMenu(anchor, active = ref(true)) {
  const close = vi.fn()
  const wrapper = mount(
    {
      setup() {
        const backdropEl = ref(null)
        const menuEl = ref(null)
        useFloatingMenu({
          backdropEl,
          menuEl,
          anchor: () => anchor.value,
          active: () => active.value,
          onClose: close,
        })
        return { backdropEl, menuEl }
      },
      template: '<div ref="backdropEl"><nav ref="menuEl"></nav></div>',
    },
    { attachTo: document.body },
  )
  return { wrapper, menu: wrapper.element.firstElementChild, close }
}

describe("useFloatingMenu", () => {
  it.each([1, 1.05, 1.5, 0.8])(
    "aligns and flips in backdrop coordinates at %sx zoom",
    async (zoom) => {
      vi.stubGlobal("innerWidth", 600 * zoom)
      vi.stubGlobal("innerHeight", 400 * zoom)
      document.documentElement.style.zoom = String(zoom)
      const anchor = ref({ x: 320 * zoom, y: 120 * zoom, align: "end" })
      vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function () {
        return this.tagName === "NAV" ? 160 : 0
      })
      vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(function () {
        return this.tagName === "NAV" ? 100 : 0
      })
      const { menu } = mountMenu(anchor)
      const check = (x, y) => {
        expect(parseFloat(menu.style.left)).toBeCloseTo(x)
        expect(parseFloat(menu.style.top)).toBeCloseTo(y)
      }
      check(160, 120)
      anchor.value.align = "start"
      await nextTick()
      check(320, 120)
      anchor.value = { x: 590 * zoom, y: 360 * zoom, flipY: 324 * zoom }
      await nextTick()
      check(436, 224)
      delete anchor.value.flipY
      await nextTick()
      check(436, 260)
      vi.stubGlobal("innerWidth", 80 * zoom)
      vi.stubGlobal("innerHeight", 40 * zoom)
      window.dispatchEvent(new Event("resize"))
      check(4, 4)
    },
  )

  it.each([
    [-1, "1.25", 1.25],
    [0, "1.25", 1.25],
    [Infinity, "1.25", 1.25],
    [NaN, "-1", 1],
    [NaN, "0", 1],
    [NaN, "invalid", 1],
    [NaN, "Infinity", 1],
  ])("resolves backdrop zoom %s and root zoom %s to %s", (backdropZoom, rootZoom, expected) => {
    const { wrapper, menu } = mountMenu(ref({ x: 150, y: 100 }))
    Object.defineProperty(wrapper.element, "currentCSSZoom", { value: backdropZoom })
    vi.spyOn(document.documentElement.style, "zoom", "get").mockReturnValue(rootZoom)
    window.dispatchEvent(new Event("resize"))
    expect(menu.style.left).toBe(`${150 / expected}px`)
    expect(menu.style.top).toBe(`${100 / expected}px`)
  })

  it("preserves the root zoom when layout dimensions round to integer CSS pixels", async () => {
    document.documentElement.style.zoom = "1.05"
    const { wrapper, menu } = mountMenu(ref({ x: 903, y: 420, align: "end" }))
    vi.spyOn(wrapper.element, "getBoundingClientRect").mockReturnValue(
      new DOMRect(0, 0, 2301, 1031),
    )
    Object.defineProperties(wrapper.element, {
      offsetWidth: { value: Math.round(2301 / 1.05) },
      offsetHeight: { value: Math.round(1031 / 1.05) },
    })
    vi.spyOn(menu, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 192.25 * 1.05, 140))
    Object.defineProperty(menu, "offsetWidth", { value: 192 })
    window.dispatchEvent(new Event("resize"))
    expect(parseFloat(menu.style.left)).toBeCloseTo(903 / 1.05 - 192.25, 5)
    expect(parseFloat(menu.style.top)).toBeCloseTo(400, 5)

    const renderedZoom = Math.fround(1.05)
    Object.defineProperty(wrapper.element, "currentCSSZoom", { value: renderedZoom })
    window.dispatchEvent(new Event("resize"))
    expect(parseFloat(menu.style.top) * renderedZoom).toBeCloseTo(420, 8)
  })

  it.each([
    [401, 199, 100, 80],
    [399, 201, 100, 80],
    [400, 100, 100, 40],
  ])("accounts for layout dimensions of %s by %s at 1.5x zoom", (width, height, left, top) => {
    document.documentElement.style.zoom = "1.5"
    const { wrapper, menu } = mountMenu(ref({ x: 150, y: 120 }))
    vi.spyOn(wrapper.element, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 600, 300))
    Object.defineProperties(wrapper.element, {
      offsetWidth: { value: width },
      offsetHeight: { value: height },
    })
    window.dispatchEvent(new Event("resize"))
    expect(menu.style.left).toBe(`${left}px`)
    expect(menu.style.top).toBe(`${top}px`)
  })

  it("observes sizes and captures Escape only while open, including after reopening", async () => {
    const observe = vi.fn()
    const disconnect = vi.fn()
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe = observe
        disconnect = disconnect
      },
    )
    const add = vi.spyOn(window, "addEventListener")
    const remove = vi.spyOn(window, "removeEventListener")
    const active = ref(false)
    const { wrapper, menu, close } = mountMenu(ref({ x: 40, y: 50 }), active)
    const bubble = vi.fn()
    wrapper.element.addEventListener("keydown", bubble)
    const key = (key) =>
      menu.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }))
    expect(observe).not.toHaveBeenCalled()
    expect(add).not.toHaveBeenCalledWith("resize", expect.anything())
    for (let i = 1; i <= 2; i++) {
      active.value = true
      await nextTick()
      expect(observe).toHaveBeenCalledWith(menu, { box: "border-box" })
      expect(observe).toHaveBeenCalledWith(wrapper.element)
      expect(add).toHaveBeenCalledWith("resize", expect.any(Function))
      expect(add).toHaveBeenCalledWith("keydown", expect.any(Function), true)
      bubble.mockClear()
      expect(key("Escape")).toBe(false)
      expect(close).toHaveBeenCalledTimes(i)
      expect(bubble).not.toHaveBeenCalled()
      expect(key("Enter")).toBe(true)
      expect(bubble).toHaveBeenCalledOnce()
      if (i === 1) {
        active.value = false
        expect(disconnect).toHaveBeenCalledOnce()
        expect(key("Escape")).toBe(true)
      } else wrapper.unmount()
      expect(disconnect).toHaveBeenCalledTimes(i)
      expect(remove).toHaveBeenCalledWith("resize", expect.any(Function))
      expect(remove).toHaveBeenCalledWith("keydown", expect.any(Function), true)
    }
  })
})
