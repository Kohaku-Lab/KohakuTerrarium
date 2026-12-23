import { readFileSync } from "node:fs"
import { afterEach, describe, expect, it } from "vitest"

import { createPopper } from "@popperjs/core"
import { createPopper as stockCreatePopper } from "@popperjs/core/dist/index.mjs"
import { scalePx } from "./popperZoom"

// Geometry as a browser reports it under `html { zoom }`: rects in
// zoomed px, offset/client sizes in CSS px.
function rect(x, y, width, height) {
  return { x, y, left: x, top: y, width, height, right: x + width, bottom: y + height, toJSON() {} }
}

function stubBox(el, { zoom, x, y, width, height }) {
  el.getBoundingClientRect = () => rect(x * zoom, y * zoom, width * zoom, height * zoom)
  for (const [key, value] of Object.entries({
    offsetWidth: width,
    offsetHeight: height,
    clientWidth: width,
    clientHeight: height,
  })) {
    Object.defineProperty(el, key, { configurable: true, get: () => value })
  }
  Object.defineProperty(el, "currentCSSZoom", { configurable: true, get: () => zoom })
}

function mount(zoom, { withArrow = false } = {}) {
  const reference = document.createElement("button")
  const popper = document.createElement("div")
  popper.style.position = "absolute"
  document.body.append(reference, popper)
  stubBox(reference, { zoom, x: 600, y: 250, width: 40, height: 30 })
  stubBox(popper, { zoom, x: 0, y: 0, width: 100, height: 50 })
  let arrowEl = null
  if (withArrow) {
    arrowEl = document.createElement("span")
    arrowEl.setAttribute("data-popper-arrow", "")
    popper.append(arrowEl)
    stubBox(arrowEl, { zoom, x: 0, y: 0, width: 10, height: 10 })
    Object.defineProperty(arrowEl, "offsetParent", { configurable: true, get: () => popper })
  }
  return { reference, popper, arrowEl }
}

// Element Plus hands its own modifier list to createPopper and setOptions.
const EP_MODIFIERS = [
  { name: "flip", enabled: false },
  { name: "preventOverflow", enabled: false },
  { name: "computeStyles", options: { gpuAcceleration: false } },
  { name: "arrow", options: { padding: 5 } },
]

async function place(factory, zoom, placement = "bottom", opts = {}) {
  const { reference, popper, arrowEl } = mount(zoom, opts)
  const instance = factory(reference, popper, { placement, modifiers: EP_MODIFIERS })
  await instance.update()
  const state = instance.state
  instance.destroy()
  return { state, arrowEl }
}

afterEach(() => {
  document.body.innerHTML = ""
})

describe("popperZoom createPopper", () => {
  it("is what `@popperjs/core` resolves to, in both vite and vitest", async () => {
    const { state } = await place(createPopper, 1)
    const names = state.orderedModifiers.map((m) => m.name)
    expect(names).toContain("cssZoom")
    for (const file of ["../../../vite.config.js", "../../../vitest.config.js"]) {
      const config = readFileSync(new URL(file, import.meta.url), "utf8")
      expect(config).toMatch(
        /find: \/\^@popperjs\\\/core\$\/,\s*replacement: fileURLToPath\(new URL\("\.\/src\/design\/menu\/popperZoom\.js"/,
      )
    }
  })

  it("leaves positions untouched at zoom 1", async () => {
    const ours = await place(createPopper, 1, "bottom", { withArrow: true })
    const stock = await place(stockCreatePopper, 1, "bottom", { withArrow: true })
    expect(ours.state.styles.popper).toEqual(stock.state.styles.popper)
    expect(ours.state.styles.arrow).toEqual(stock.state.styles.arrow)
    expect(ours.state.styles.popper).toMatchObject({ left: "570px", top: "280px" })
  })

  it("writes CSS px that land under the reference when html is zoomed", async () => {
    const stock = await place(stockCreatePopper, 1.5)
    expect(stock.state.styles.popper.left).not.toBe("570px")
    for (const zoom of [1.15, 1.5, 2]) {
      const { state } = await place(createPopper, zoom)
      expect(parseFloat(state.styles.popper.left)).toBeCloseTo(570, 0)
      expect(parseFloat(state.styles.popper.top)).toBeCloseTo(280, 0)
    }
  })

  it("keeps bottom/right anchored placements aligned", async () => {
    const top = await place(createPopper, 1.5, "top")
    const atZoom1 = await place(createPopper, 1, "top")
    expect(parseFloat(top.state.styles.popper.bottom)).toBeCloseTo(
      parseFloat(atZoom1.state.styles.popper.bottom),
      5,
    )
    expect(top.state.styles.popper.left).toBe(atZoom1.state.styles.popper.left)
  })

  it("centres the arrow on the reference and restores zoomed geometry after it", async () => {
    const { state } = await place(createPopper, 1.5, "bottom", { withArrow: true })
    expect(state.modifiersData.arrow).toMatchObject({ x: 45, centerOffset: 0 })
    expect(state.styles.arrow.left).toBe("45px")
    expect(state.rects.reference).toMatchObject({ x: 900, width: 60 })
    expect(state.rects.popper).toMatchObject({ width: 150, height: 75 })
  })

  it("stays aligned when a modifier restarts the cycle the way flip does", async () => {
    const restartOnce = {
      name: "restartOnce",
      enabled: true,
      phase: "main",
      data: {},
      fn({ state, name }) {
        if (state.modifiersData[name].done) return
        state.modifiersData[name].done = true
        state.reset = true
      },
    }
    const { reference, popper } = mount(1.5)
    const instance = createPopper(reference, popper, {
      placement: "bottom",
      modifiers: [...EP_MODIFIERS, restartOnce],
    })
    await instance.update()
    expect(instance.state.modifiersData.restartOnce.done).toBe(true)
    expect(instance.state.rects.popper).toMatchObject({ width: 150, height: 75 })
    expect(parseFloat(instance.state.styles.popper.left)).toBeCloseTo(570, 0)
    instance.destroy()
  })

  it("survives Element Plus calling setOptions with its own modifiers", async () => {
    const { reference, popper } = mount(1.5)
    const instance = createPopper(reference, popper, { modifiers: EP_MODIFIERS })
    await instance.setOptions({
      placement: "bottom",
      modifiers: [...EP_MODIFIERS, { name: "applyStyles", enabled: false }],
    })
    const names = instance.state.orderedModifiers.map((m) => m.name)
    expect(names.indexOf("cssZoomArrowEnter")).toBeLessThan(names.indexOf("arrow"))
    expect(names.indexOf("arrow")).toBeLessThan(names.indexOf("cssZoomArrowLeave"))
    expect(names.indexOf("computeStyles")).toBeLessThan(names.indexOf("cssZoom"))
    expect(instance.state.styles.popper).toMatchObject({ left: "570px", top: "280px" })
    instance.destroy()
  })
})

describe("scalePx", () => {
  it("scales every px length and leaves other values alone", () => {
    expect(scalePx("translate(300px, -15px)", 0.5)).toBe("translate(150px, -7.5px)")
    expect(scalePx("12.5px", 2)).toBe("25px")
    expect(scalePx("", 2)).toBe("")
    expect(scalePx(undefined, 2)).toBeUndefined()
    expect(scalePx("auto", 2)).toBe("auto")
  })
})
