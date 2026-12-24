import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, nextTick, ref } from "vue"

import { useGlide } from "./useGlide"

const over = (x, to = 400) => [
  { x: 0, y: 0 },
  { x, y: 0 },
  { x, y: 300 },
  { x: to, y: 300 },
]

let scope, points, drawn

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["performance", "requestAnimationFrame", "cancelAnimationFrame"] })
  points = ref(over(50))
  scope = effectScope()
  scope.run(() => {
    drawn = useGlide(
      () => points.value,
      () => "right",
    )
  })
})
afterEach(() => {
  scope.stop()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const lead = async (next) => {
  points.value = next
  await nextTick()
}
const column = () => drawn.value[1].x

it("a line that takes another course goes there and then rests", async () => {
  await lead(over(350))
  expect(column()).toBe(50)
  vi.advanceTimersByTime(60)
  expect(column()).toBeGreaterThan(50)
  expect(column()).toBeLessThan(350)
  vi.advanceTimersByTime(200)
  expect(drawn.value).toEqual(points.value)
  expect(vi.getTimerCount()).toBe(0)
})

it("a line whose card goes on while it is under way arrives with it", async () => {
  await lead(over(350))
  vi.advanceTimersByTime(60)
  const was = column()
  await lead(over(350, 410))
  expect(column()).toBeCloseTo(was)
  expect(drawn.value.at(-1).x).toBe(410)
  vi.advanceTimersByTime(110)
  expect(drawn.value).toEqual(points.value)
})

it("a page that was busy for longer than the way takes has the line there", async () => {
  await lead(over(350))
  const now = performance.now()
  const clock = vi.spyOn(performance, "now").mockImplementation(() => now + 400)
  await lead(over(350, 410))
  vi.advanceTimersByTime(20)
  clock.mockRestore()
  expect(drawn.value).toEqual(points.value)
  expect(vi.getTimerCount()).toBe(0)
})

it("a line that only follows its card, or whose ends both moved, is simply there", async () => {
  await lead(over(60, 410))
  expect(drawn.value).toEqual(points.value)
  await lead(over(300, 700).map((p) => ({ x: p.x + 90, y: p.y })))
  expect(drawn.value).toEqual(points.value)
})

it("a line does not glide for somebody who wants less motion", async () => {
  vi.stubGlobal("matchMedia", () => ({ matches: true }))
  await lead(over(350))
  expect(drawn.value).toEqual(points.value)
})
