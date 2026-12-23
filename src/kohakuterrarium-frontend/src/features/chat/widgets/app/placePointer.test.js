import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { pointerScript } from "./appDocument.js"
import { placePointer } from "./placePointer.js"

let root, pointer, onPlace, onCancel, reacted
const box = (el, left, top, width, height) => {
  el.getBoundingClientRect = () => ({
    left,
    top,
    width,
    height,
    right: left + width,
    bottom: top + height,
  })
}
function fire(type, target, { x = 0, y = 0, ...init } = {}) {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    composed: true,
    clientX: x,
    clientY: y,
    ...init,
  })
  Object.defineProperty(event, "pointerType", { value: init.pointerType || "mouse" })
  target.dispatchEvent(event)
  return event
}
function press(target, from = {}, to = from) {
  fire("pointerdown", target, from)
  fire("pointermove", target, to)
  fire("pointerup", target, to)
  return fire("click", target, to)
}

beforeEach(() => {
  vi.useFakeTimers()
  document.body.innerHTML = `<div id="outside">out</div><main>
    <section class="card wide big"><p>Three <b>regions</b> are slow.</p><p id="two">Second</p></section>
    <svg><rect id="us" /><title>x</title></svg><canvas id="game"></canvas><button aria-label="Go">→</button></main>`
  root = document.querySelector("main")
  reacted = vi.fn()
  root.addEventListener("click", reacted)
  root.addEventListener("pointerdown", reacted)
  ;[onPlace, onCancel] = [vi.fn(), vi.fn()]
  document.elementFromPoint = () => root.querySelector("b")
})
afterEach(() => {
  pointer?.destroy()
  delete document.elementFromPoint
  vi.useRealTimers()
})
const start = (options = {}) => {
  pointer = placePointer(root, { onPlace, onCancel, ...options })
  pointer.set(true)
}
const $ = (selector) => root.querySelector(selector)

describe("placePointer", () => {
  it("takes the element under a click, and nothing in the root reacts to it", () => {
    start()
    expect(press($("b")).defaultPrevented).toBe(true)
    expect(onPlace).toHaveBeenCalledTimes(1)
    expect(onPlace.mock.calls[0][0]).toEqual({
      element: "section.card.wide > p:nth-of-type(1) > b",
      text: "regions",
      label: "regions",
    })
    expect(reacted).not.toHaveBeenCalled()
  })

  it("is over after one place, and the root works again", () => {
    start()
    press($("b"))
    vi.advanceTimersByTime(500)
    press($("b"))
    expect(onPlace).toHaveBeenCalledTimes(1)
    expect(reacted).toHaveBeenCalled()
    expect(document.querySelector("style[data-x], head style")).toBe(null)
  })

  it("names an element by its label, its id or its tag", () => {
    for (const [selector, element, label] of [
      ["button", "button", "Go"],
      ["#us", "rect#us", "us"],
      ["#two", "p#two", "Second"],
    ]) {
      start()
      press($(selector))
      expect(onPlace.mock.lastCall[0]).toMatchObject({ element, label })
      pointer.destroy()
    }
  })

  it("takes the box of a drag on a drawing as shares of the drawing", () => {
    box($("canvas"), 100, 100, 200, 100)
    start()
    press($("canvas"), { x: 200, y: 180 }, { x: 120, y: 125 })
    expect(onPlace.mock.calls[0][0]).toMatchObject({
      of: "canvas",
      box: [0.1, 0.25, 0.5, 0.8],
      label: "game",
    })
  })

  it("takes the point of a click on a drawing", () => {
    box($("canvas"), 100, 100, 200, 100)
    start()
    press($("canvas"), { x: 150, y: 150 })
    expect(onPlace.mock.calls[0][0].box).toEqual([0.25, 0.5, 0.25, 0.5])
  })

  it("takes the smallest element that holds a drag over the page", () => {
    box(root, 0, 0, 1000, 500)
    box($("section"), 0, 0, 900, 200)
    box($("p"), 0, 0, 900, 30)
    box($("b"), 40, 0, 50, 20)
    start()
    press($("b"), { x: 50, y: 10 }, { x: 250, y: 100 })
    expect(onPlace.mock.calls[0][0]).toMatchObject({
      element: "section.card.wide",
      label: "",
      of: "page",
      box: [0.05, 0.02, 0.25, 0.2],
    })
  })

  it("lets a finger scroll: a moved touch takes nothing, but draws a box on a picture", () => {
    box($("canvas"), 0, 0, 100, 100)
    start()
    const touch = { pointerType: "touch" }
    expect(fire("touchstart", $("b")).defaultPrevented).toBe(false)
    press($("b"), { x: 0, y: 0, ...touch }, { x: 0, y: 90, ...touch })
    expect(onPlace).not.toHaveBeenCalled()
    fire("pointerdown", $("b"), touch)
    fire("pointercancel", $("b"), touch)
    fire("pointerup", $("b"), touch)
    expect(onPlace).not.toHaveBeenCalled()
    press($("canvas"), { x: 10, y: 10, ...touch }, { x: 50, y: 60, ...touch })
    expect(onPlace.mock.calls[0][0].box).toEqual([0.1, 0.1, 0.5, 0.6])
  })

  it("takes only the elements it is told to, and nothing outside the root", () => {
    start({ blocks: "p" })
    press($("b"))
    expect(onPlace.mock.calls[0][0]).toEqual({
      element: "p",
      text: "Three regions are slow.",
      label: "Three regions are slow.",
    })
    pointer.set(true)
    press($("#two"), { x: 0 }, { x: 300 })
    expect(onPlace.mock.lastCall[0]).toEqual({ element: "p", text: "Second", label: "Second" })
    onPlace.mockClear()
    pointer.set(true)
    press($("button"))
    const outside = document.querySelector("#outside")
    expect(press(outside).defaultPrevented).toBe(false)
    expect(onPlace).not.toHaveBeenCalled()
  })

  it("gives up on Escape without letting the page see the key", () => {
    start()
    const seen = vi.fn()
    window.addEventListener("keydown", seen)
    const key = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })
    root.dispatchEvent(key)
    window.removeEventListener("keydown", seen)
    expect(onCancel).toHaveBeenCalledTimes(1)
    expect([seen.mock.calls.length, key.defaultPrevented]).toEqual([0, true])
    press($("b"))
    expect(onPlace).not.toHaveBeenCalled()
  })
})

it("works as the text the app frame gets", () => {
  const posted = []
  const listeners = {}
  const parent = { postMessage: (message) => posted.push(message) }
  const frame = { addEventListener: (name, fn) => (listeners[name] = fn) }
  new Function("window", "parent", pointerScript())(frame, parent)
  const ask = (source, on) =>
    listeners.message({ source, data: { jsonrpc: "2.0", method: "kt/point", params: { on } } })
  ask({}, true)
  press($("b"))
  expect(posted).toEqual([])
  ask(parent, true)
  press($("b"))
  expect(posted).toHaveLength(1)
  expect(posted[0]).toMatchObject({ method: "kt/pointed", params: { label: "regions" } })
})
