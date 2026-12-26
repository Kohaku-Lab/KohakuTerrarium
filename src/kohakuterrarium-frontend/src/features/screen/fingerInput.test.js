// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { HOLD_MS, fingerInput } from "./fingerInput"

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

const at = ({ clientX, clientY }) => ({ x: clientX * 2, y: clientY * 2 })
const left = (what, x, y) => ({ do: what, x, y, button: "left" })
const right = (what, x, y) => ({ do: what, x, y, button: "right" })

/** What a finger does: "x,y" is a place on the picture, a number a rest in ms. */
const WAYS = [
  [
    "a tap clicks where it came down",
    ["10,10", 100, "13,12"],
    [left("down", 20, 20), left("up", 20, 20)],
  ],
  [
    "a drag scrolls, as far as the finger went on the screen",
    ["10,100", "10,80", "10,40", "10,0"],
    [
      { do: "scroll", x: 20, y: 200, dx: 0, dy: 1 },
      { do: "scroll", x: 20, y: 200, dx: 0, dy: 1 },
    ],
  ],
  [
    "a rest clicks the right button",
    ["10,10", HOLD_MS, "11,11"],
    [right("down", 20, 20), right("up", 20, 20)],
  ],
  [
    "a drag after a rest drags",
    ["10,10", HOLD_MS, "40,10", "50,10"],
    [
      left("down", 20, 20),
      { do: "move", x: 80, y: 20 },
      { do: "move", x: 100, y: 20 },
      left("up", 100, 20),
    ],
  ],
  ["a rest in the middle of a scroll presses nothing", ["10,100", "10,80", HOLD_MS, "10,79"], []],
]

function play(way, { end = "pointerup", touched = false } = {}) {
  const sent = []
  const send = (step) => sent.push(step)
  const finger = fingerInput({ send, at, share: () => 0.5, touched: () => touched })
  const event = (place, more) => {
    const [clientX, clientY] = place.split(",").map(Number)
    return { pointerId: 1, clientX, clientY, ...more }
  }
  let place = way[0]
  finger.down(event(place))
  for (const next of way.slice(1)) {
    if (typeof next === "number") vi.advanceTimersByTime(next)
    else finger.move(event((place = next)))
  }
  const pressed = finger.up(event(place, { type: end }))
  return { sent, pressed, finger, event }
}

describe("a finger on the picture of a screen", () => {
  it.each(WAYS)("%s", (_name, way, steps) => {
    const { sent, pressed } = play(way)
    expect(sent).toEqual(steps)
    expect(pressed).toBe(steps.some((step) => step.do === "up"))
  })

  it("is on a screen for fingers what it is, and a swipe there is no place that was pressed", () => {
    const rest = play(["10,10", HOLD_MS, "11,10"], { touched: true })
    const moved = { do: "move", x: 22, y: 20 }
    expect(rest.sent).toEqual([left("down", 20, 20), moved, left("up", 22, 20)])
    expect(rest.pressed).toBe(true)
    const swipe = play(["10,90", "10,40", "10,10"], { touched: true })
    expect(swipe.sent.map((step) => step.do)).toEqual(["down", "move", "move", "up"])
    expect(swipe.pressed).toBe(false)
  })

  it("never leaves the button down, and a taken away touch clicks nothing", () => {
    const drag = play(["10,10", HOLD_MS, "40,10"], { end: "pointercancel" })
    expect(drag.sent.at(-1)).toEqual(left("up", 80, 20))
    expect(play(["10,10"], { end: "pointercancel" }).sent).toEqual([])
  })

  it("follows the first of two fingers", () => {
    const { sent, finger, event } = play(["10,10"])
    sent.length = 0
    finger.down(event("10,10"))
    finger.down(event("90,90", { pointerId: 2 }))
    finger.move(event("90,20", { pointerId: 2 }))
    finger.up(event("90,20", { pointerId: 2 }))
    expect(sent).toEqual([])
    finger.up(event("10,10"))
    expect(sent).toEqual([left("down", 20, 20), left("up", 20, 20)])
  })
})
