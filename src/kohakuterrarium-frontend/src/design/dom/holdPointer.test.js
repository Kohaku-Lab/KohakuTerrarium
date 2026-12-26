import { expect, it, vi } from "vitest"

import { holdPointer } from "./holdPointer"

const pointer = (type, pointerId) => Object.assign(new Event(type), { pointerId })

/** Whether the browser may scroll along with a finger that moves now. */
function mayScroll() {
  return window.dispatchEvent(new Event("touchmove", { cancelable: true }))
}

it("keeps the browser from scrolling along for as long as the pointer is held", () => {
  const [move, end] = [vi.fn(), vi.fn()]
  holdPointer(pointer("pointerdown", 1), { move, end })
  expect(mayScroll()).toBe(false)
  window.dispatchEvent(pointer("pointerup", 2))
  expect(mayScroll()).toBe(false)
  window.dispatchEvent(pointer("pointerup", 1))
  expect(mayScroll()).toBe(true)
  expect(end).toHaveBeenCalledOnce()

  holdPointer(pointer("pointerdown", 1), { move })()
  expect(mayScroll()).toBe(true)
})
