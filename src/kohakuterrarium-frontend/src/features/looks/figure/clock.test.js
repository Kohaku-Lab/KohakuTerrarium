import { afterAll, beforeAll, expect, it, vi } from "vitest"

import { onClock, stir } from "@/features/looks/figure/clock"

beforeAll(() => vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "performance"] }))
afterAll(() => vi.useRealTimers())

/** A drawing that wants to be called again after `ms`, with the times it was called at. */
function drawing(ms) {
  const at = []
  const draw = (now) => {
    at.push(now)
    return now + ms
  }
  return { at, draw, leave: onClock(draw) }
}

it("leaves the page alone until a drawing is due, and answers what happens at once", () => {
  const slow = drawing(10_000)
  const fast = drawing(1000)
  vi.advanceTimersByTime(9500)
  expect([slow.at.length, fast.at.length]).toEqual([1, 10])
  fast.leave()
  expect(vi.getTimerCount()).toBe(1)
  stir()
  vi.advanceTimersByTime(60)
  expect([slow.at.length, fast.at.length]).toEqual([2, 10])
  slow.leave()
  expect(vi.getTimerCount()).toBe(0)
})

it("does not call one more than 20 times a second, whatever happens", () => {
  const { at, leave } = drawing(0)
  for (let ms = 0; ms < 1000; ms += 5) {
    stir()
    vi.advanceTimersByTime(5)
  }
  leave()
  expect(at.length).toBeGreaterThan(15)
  expect(at.length).toBeLessThan(22)
})

it("draws each at its own times, whoever moves beside it", () => {
  const all = [120, 90, 80].map((ms) => ({ ms, ...drawing(ms) }))
  vi.advanceTimersByTime(3000)
  for (const { ms, at, leave } of all) {
    leave()
    const stood = at.slice(1).map((now, n) => now - at[n])
    expect(Math.max(...stood) - Math.min(...stood), `${ms} ms`).toBeLessThan(3)
  }
})

it("forgets a drawing that leaves while it draws", () => {
  let calls = 0
  const leave = onClock((now) => {
    calls++
    leave()
    return now
  })
  vi.advanceTimersByTime(1000)
  expect(calls).toBe(1)
})

it("stands still while another window is in front, but for what happens", () => {
  const { at, leave } = drawing(100)
  vi.advanceTimersByTime(1000)
  const before = at.length
  const inFront = vi.spyOn(document, "hasFocus").mockReturnValue(false)
  window.dispatchEvent(new Event("blur"))
  vi.advanceTimersByTime(5000)
  expect(at.length).toBe(before)
  stir()
  vi.advanceTimersByTime(5000)
  expect(at.length).toBe(before + 1)
  window.dispatchEvent(new Event("focus"))
  vi.advanceTimersByTime(1000)
  expect(at.length).toBeGreaterThan(before + 8)
  inFront.mockRestore()
  leave()
})
