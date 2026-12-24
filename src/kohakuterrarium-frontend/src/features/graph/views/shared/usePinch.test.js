import { mount } from "@vue/test-utils"
import { expect, it, vi } from "vitest"
import { h, ref } from "vue"

import { pinched, usePinch } from "./usePinch"

const P = (x, y) => ({ x, y })
const from = { x: 40, y: 20, zoom: 0.5 }
const under = ({ x, y, zoom }, at) => [(at.x - x) / zoom, (at.y - y) / zoom]

it.each([
  ["apart", [P(100, 100), P(200, 100)], [P(50, 100), P(250, 100)], 1],
  ["together and aside", [P(100, 100), P(300, 100)], [P(180, 160), P(280, 160)], 0.25],
])("keeps under two fingers what they took hold of: %s", (_, before, now, zoom) => {
  const view = pinched(from, before, now)
  expect(view.zoom).toBeCloseTo(zoom)
  for (const i of [0, 1])
    under(view, now[i]).forEach((value, axis) =>
      expect(value).toBeCloseTo(under(from, before[i])[axis]),
    )
})

it("keeps the zoom in its limits and still follows the fingers", () => {
  const view = pinched(from, [P(100, 100), P(200, 100)], [P(0, 130), P(900, 130)], () => 2)
  expect(view.zoom).toBe(2)
  const [x, y] = under(view, P(450, 130))
  expect([x, y]).toEqual(under(from, P(150, 100)))
})

it("follows the fingers when the words under them are written anew meanwhile", () => {
  const setViewport = vi.fn()
  const el = ref(null)
  const limits = { min: 0.1, max: 2 }
  const setup = () => {
    usePinch({ el, getViewport: () => from, setViewport, limits, began: () => {} })
    return () => h("div", { ref: el }, [h("p")])
  }
  const page = mount({ setup }, { attachTo: document.body })
  const words = page.find("p").element
  const touch = (kind, ...places) => {
    const event = new Event(kind, { bubbles: true, cancelable: true })
    const touches = places.map((x) => ({ clientX: x, clientY: 100, target: words }))
    words.dispatchEvent(Object.assign(event, { touches }))
  }
  touch("touchstart", 100)
  touch("touchstart", 100, 200)
  words.remove()
  touch("touchmove", 50, 250)
  expect(setViewport.mock.lastCall[0].zoom).toBeCloseTo(1)
  touch("touchend", 50)
  touch("touchend")
  setViewport.mockClear()
  touch("touchmove", 0, 300)
  expect(setViewport).not.toHaveBeenCalled()
  page.unmount()
})
