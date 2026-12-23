import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import TabDragAvatar from "@/features/shell/tabs/strip/TabDragAvatar.vue"
import { _resetForTests, useSplitDrag } from "@/features/shell/tabs/strip/useSplitDrag"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const tabEl = (rect = { left: 0, top: 0, width: 100, height: 32 }) => ({
  getBoundingClientRect: () => rect,
  setPointerCapture() {},
  releasePointerCapture() {},
  hasPointerCapture: () => false,
  addEventListener() {},
  removeEventListener() {},
  closest: () => null,
})

function pointerEvent(type, x, y) {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    clientX: x,
    clientY: y,
    button: 0,
    buttons: 1,
  })
  Object.defineProperty(event, "pointerId", { value: 1 })
  Object.defineProperty(event, "pointerType", { value: "mouse" })
  return event
}

const move = (x, y) => window.dispatchEvent(pointerEvent("pointermove", x, y))
const up = (x, y) => window.dispatchEvent(pointerEvent("pointerup", x, y))
const avatar = () => document.querySelector('[data-test="tab-drag-avatar"]')
const tick = () => new Promise((resolve) => setTimeout(resolve, 0))

let drag
let wrapper

function press(info = { title: "a" }) {
  const el = tabEl()
  drag.onTabPointerDown(
    {
      button: 0,
      pointerId: 1,
      pointerType: "mouse",
      clientX: 20,
      clientY: 10,
      target: el,
      currentTarget: el,
    },
    "tg_1",
    "code-editor:a",
    info,
  )
}

beforeEach(() => {
  localStorage.clear()
  _resetForTests()
  document.documentElement.classList.remove("kt-tab-dragging")
  setActivePinia(createPinia())
  useTabsStore().openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
  drag = useSplitDrag()
  wrapper = mount(TabDragAvatar)
})

afterEach(() => {
  wrapper?.unmount()
  _resetForTests()
  document.documentElement.classList.remove("kt-tab-dragging")
})

describe("TabDragAvatar", () => {
  it("follows the pointer and snaps to the hovered strip row within its edges", async () => {
    const strip = document.createElement("div")
    strip.setAttribute("data-tab-strip", "tg_1")
    document.body.append(strip)
    let hovered = document.body
    document.elementFromPoint = () => hovered
    drag.registerStrip(
      "tg_1",
      () => [{ id: "code-editor:a", left: 0, width: 100 }],
      () => ({ left: 100, right: 400, top: 8, height: 32, scrollLeft: 0 }),
    )
    press({ title: "a", icon: "i", active: true })
    await tick()
    expect(avatar()).toBe(null)

    move(300, 200)
    await tick()
    expect(avatar().style.left).toBe("280px")
    expect(avatar().style.top).toBe("190px")
    expect(avatar().style.width).toBe("100px")
    expect(avatar().style.height).toBe("32px")

    hovered = strip
    move(300, 200)
    await tick()
    expect(avatar().style.left).toBe("280px")
    expect(avatar().style.top).toBe("8px")

    move(120, 500)
    await tick()
    expect(avatar().style.left).toBe("100px")
    expect(avatar().style.top).toBe("8px")
    up(120, 500)

    hovered = document.body
    await tick()
    expect(avatar()).toBe(null)
    delete document.elementFromPoint
    strip.remove()
  })

  it("hides while the pointer is outside the window and shows again on return", async () => {
    document.elementFromPoint = () => document.body
    press()
    move(300, 200)
    await tick()
    expect(avatar()).not.toBe(null)

    move(window.innerWidth + 20, 200)
    await tick()
    expect(avatar()).toBe(null)

    move(320, 220)
    await tick()
    expect(avatar()).not.toBe(null)
    expect(avatar().style.left).toBe("300px")
    up(320, 220)
    delete document.elementFromPoint
  })

  it("goes away on pointerup, Escape and pointercancel", async () => {
    document.elementFromPoint = () => document.body
    const ends = [
      () => up(300, 200),
      () => window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })),
      () => window.dispatchEvent(pointerEvent("pointercancel", 300, 200)),
    ]
    for (const end of ends) {
      press()
      move(300, 200)
      await tick()
      expect(avatar()).not.toBe(null)
      end()
      await tick()
      expect(avatar()).toBe(null)
    }
    delete document.elementFromPoint
  })
})
