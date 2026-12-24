import { expect, it } from "vitest"

import { createTempo } from "@/features/looks/play/tempo"

const loop = { ms: [250, 250, 250, 250] }
const ALL = { work: loop, busy: loop, wait: loop, idle: loop, sleep: loop }
const STEP = 50

/** The loops a figure begins, as `[name, second]`, while `script` ([second, situation]) runs. */
function begins(script, seconds, loops = ALL) {
  const tempo = createTempo(loops, { random: () => 0 })
  const seen = []
  let before = ""
  for (let now = 0; now <= seconds * 1000; now += STEP) {
    tempo.want(script.findLast(([at]) => at * 1000 <= now)[1], now)
    const at = tempo.at(now)
    const key = at ? `${at.action}:${at.frame}` : ""
    if (at?.frame === 0 && key !== before) seen.push([at.action, now / 1000])
    before = key
  }
  return seen
}
const times = (seen, name) => seen.filter(([it]) => it === name).map(([, at]) => at)

it("works quietly and shows the strong loop at the start and every 20 seconds", () => {
  const seen = begins([[0, "busy"]], 45)
  expect(times(seen, "busy")).toEqual([0, 20, 40])
  expect(seen[1]).toEqual(["work", 1])
})

it("calls the user at once, in the middle of a loop, and later less often", () => {
  const seen = begins(
    [
      [0, "busy"],
      [5.5, "wait"],
    ],
    90,
  )
  expect(times(seen, "wait")).toEqual([5.5, 26.5, 67.5])
})

it("stands still for long when idle and stops working when the work ends", () => {
  const seen = begins(
    [
      [0, "busy"],
      [3, "idle"],
    ],
    40,
  )
  expect(times(seen, "idle")).toEqual([18.4, 34.4])
  expect(Math.max(...times(seen, "work"))).toBeLessThan(4)
})

it.each([
  ["wait", { work: loop }],
  ["sleep", { work: loop, busy: loop }],
])("stands still for %s when it has no loop for that", (situation, loops) => {
  expect(begins([[0, situation]], 30, loops)).toEqual([])
})

it.each([
  ["works", [[0, "busy"]]],
  ["is idle", [[0, "idle"]]],
  ["sleeps", [[0, "sleep"]]],
  [
    "stops, asks and goes on",
    [
      [0, "busy"],
      [3, "idle"],
      [20, "wait"],
      [30, "busy"],
    ],
  ],
])("says when to look again, neither too late nor too often: one that %s", (_, script) => {
  const tempo = createTempo(ALL, { random: () => 0 })
  let due = 0
  let shown = ""
  let changes = 0
  let looks = 0
  for (let now = 0; now <= 60_000; now += 10) {
    const news = script.find(([at]) => at * 1000 === now)
    tempo.want(script.findLast(([at]) => at * 1000 <= now)[1], now)
    const at = tempo.at(now)
    const shows = at ? `${at.action}:${at.frame}` : ""
    if (shows !== shown) {
      expect(!!news || now >= due).toBe(true)
      changes++
    }
    shown = shows
    if (!news && now < due) continue
    due = tempo.next(now)
    looks++
  }
  expect(changes).toBeGreaterThan(3)
  expect(looks).toBeLessThan(changes * 1.2 + 5)
})
