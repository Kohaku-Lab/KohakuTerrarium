// @vitest-environment node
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

it("lets the hands go on and rest, and the event of the quiet loop happens only sometimes", () => {
  const ms = Array(8).fill(100)
  const values = [0.9, 0.1, 0.5]
  let nth = 0
  const loops = { work: { ms, again: [3, 1] } }
  const tempo = createTempo(loops, { random: () => values[nth++ % values.length] })
  tempo.want("busy", 0)
  const seen = []
  for (let now = 0; now < 60_000; now += 20) {
    const { frame } = tempo.at(now)
    if (seen.at(-1)?.[0] !== frame) seen.push([frame, now])
  }
  const steps = new Set(seen.slice(1).map(([frame], at) => `${seen[at][0]}>${frame}`))
  expect(steps).toEqual(new Set(["0>1", "1>2", "2>3", "3>1", "3>4", "4>5", "5>6", "6>7", "7>0"]))
  const events = times(seen, 4)
  const between = events.slice(1).map((at, before) => at - events[before])
  expect(events.length).toBeGreaterThan(2)
  expect(Math.min(events[0], ...between)).toBeGreaterThanOrEqual(8000)
  expect(Math.max(...between)).toBeLessThan(23_000)
  const holds = seen.slice(1).map(([, at], before) => at - seen[before][1])
  expect(Math.max(...holds)).toBeGreaterThan(800)
})

it("shows one asleep without a place too, but only one with a place breathes", () => {
  let free = false
  let given = 0
  const tempo = createTempo(
    { work: loop, sleep: { ms: [1000] } },
    { may: () => free, done: () => given++ },
  )
  const poses = (from) =>
    new Set(Array.from({ length: 50 }, (_, at) => tempo.at(from + at * 100)).map((at) => at.pose))
  tempo.want("sleep", 0)
  expect(tempo.at(0)).toMatchObject({ action: "sleep", frame: 0 })
  expect(poses(0)).toEqual(new Set([""]))
  free = true
  expect(poses(10_000).size).toBeGreaterThan(5)
  tempo.want("idle", 20_000)
  tempo.at(20_000)
  expect(given).toBe(1)
})

it("breathes while it does nothing else, also without a place, and asks for its next pose", () => {
  const tempo = createTempo({ work: loop }, { breath: 3000, may: () => false, random: () => 0.5 })
  tempo.want("busy", 0)
  const poses = []
  for (let now = 0; now < 9000; now = tempo.next(now)) poses.push(tempo.at(now))
  expect(new Set(poses.map((at) => at.action))).toEqual(new Set([""]))
  expect(new Set(poses.map((at) => at.pose)).size).toBeGreaterThan(8)
  // Eight poses a second, and one try a second for a place.
  expect(poses.length).toBeLessThan(90)
})

it("changes the pose of all who breathe at the same moments, each in a breath of her own", () => {
  const crowd = [0.1, 0.37, 0.52, 0.88].map((part) =>
    createTempo({}, { breath: 3100, random: () => part }),
  )
  const poses = crowd.map((tempo) => tempo.at(1000).pose)
  expect(new Set(poses).size).toBe(crowd.length)
  expect(new Set(crowd.map((tempo) => tempo.next(1000))).size).toBe(1)
})

const ACTS = { tea: { mood: "glad" }, cry: { mood: "sorry" }, read: { mood: "idle" } }
const picture = { ms: [1000] }
const HERS = { work: loop, sleep: picture, tea: picture, cry: picture, read: picture }
const alive = (loops = HERS) =>
  createTempo(loops, { acts: ACTS, nature: ["nod", "sway"], random: () => 0 })
/** What `tempo` shows between two seconds, each thing once in its order; "~" before a move. */
function shows(tempo, from, to) {
  const seen = []
  for (let now = from * 1000; now < to * 1000; now += STEP) {
    const at = tempo.at(now)
    const name = at ? at.action || `~${at.move}` : ""
    if (name && name !== seen.at(-1)) seen.push(name)
  }
  return seen
}

it.each([
  ["long work is done", 30, "idle", {}, HERS, "tea"],
  ["short work is done", 5, "idle", {}, HERS, "~nod"],
  ["the user stopped it", 30, "idle", { done: false }, HERS, undefined],
  ["it failed", 5, "fail", {}, HERS, "cry"],
  ["it failed and she has no act for that", 5, "fail", {}, { work: loop }, "~slump"],
  ["long work is done and she has no act for that", 30, "idle", {}, { work: loop }, "~bob"],
])("answers when %s", (_, worked, next, how, loops, first) => {
  const tempo = alive(loops)
  tempo.want("busy", 0)
  tempo.at(0)
  // It stops for a moment before that counts.
  tempo.want(next, worked * 1000, how)
  tempo.want(next, worked * 1000 + 800, how)
  expect(shows(tempo, worked + 0.8, worked + 10)[0]).toBe(first)
})

it("does things of its own when idle, never the same twice in a row", () => {
  const tempo = alive()
  tempo.want("idle", 0)
  const seen = shows(tempo, 0, 200)
  expect(new Set(seen)).toEqual(new Set(["read", "~nod"]))
  expect(seen.length).toBeGreaterThan(5)
})

it("holds what it has chosen while nothing happens, and works, sleeps and greets all the same", () => {
  const tempo = alive()
  tempo.hold("tea")
  tempo.want("idle", 0)
  expect(shows(tempo, 0, 60)).toEqual(["tea"])
  tempo.greet(60_000)
  expect(shows(tempo, 60, 90)).toEqual(["work", "tea"])
  tempo.want("busy", 90_000)
  expect(shows(tempo, 90, 95)).toEqual(["work"])
  tempo.want("sleep", 95_000)
  tempo.want("sleep", 96_000)
  expect(shows(tempo, 96, 99)).toEqual(["sleep"])
  tempo.hold("an act of another look")
  tempo.want("idle", 99_000)
  expect(shows(tempo, 99, 110)).toEqual([])
})

it("greets the user who is back, also out of its sleep, but not at work", () => {
  const tempo = alive()
  tempo.want("sleep", 0)
  tempo.at(0)
  tempo.welcome(1000)
  tempo.want("idle", 1000)
  expect(shows(tempo, 1, 5)).toEqual(["tea"])
  tempo.want("busy", 5000)
  tempo.welcome(6000)
  expect(shows(tempo, 6, 9)).toEqual(["work"])
})

it("works and calls with small moves when nothing is drawn for that", () => {
  const tempo = alive({})
  tempo.want("busy", 0)
  expect(shows(tempo, 0, 5)).toEqual(["~busy"])
  tempo.want("wait", 5000)
  expect(shows(tempo, 5, 30)).toEqual(["~call"])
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
  const [first, second] = times(seen, "idle")
  expect(first).toBeGreaterThan(18)
  expect(second - first).toBeGreaterThanOrEqual(16)
  expect(Math.max(...times(seen, "work"))).toBeLessThan(4)
})

it("stands still when it is to sleep and has no picture for that", () => {
  expect(begins([[0, "sleep"]], 30, { work: loop, busy: loop })).toEqual([])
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
