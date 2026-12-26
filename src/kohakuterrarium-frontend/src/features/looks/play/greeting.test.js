// @vitest-environment node
import { expect, it } from "vitest"

import { createStage } from "@/features/looks/play/stage"
import { createTempo } from "@/features/looks/play/tempo"
import { createVisit } from "@/features/looks/play/visit"

const loop = { ms: [500, 500] }
const WORKS = { work: loop, busy: loop, wait: loop }

/** The loops that begin within `ms` from `now` on, as `[name, when]`. */
function begins(tempo, now, ms, situation = "idle") {
  const seen = []
  for (let at = now; at < now + ms; at += 50) {
    tempo.want(situation, at)
    const before = seen.at(-1)
    const shows = tempo.at(at)
    if (shows?.frame === 0 && !(before && at - before[1] < 500)) seen.push([shows.action, at])
  }
  return seen
}

it("answers at once, each time with another of its own loops, never with the call for the user", () => {
  const tempo = createTempo(WORKS)
  expect(begins(tempo, 0, 1000)).toEqual([])
  const names = Array.from({ length: 12 }, (_, nth) => {
    const now = 1000 + nth * 2000
    tempo.greet(now)
    const seen = begins(tempo, now, 2000)
    expect(seen.map(([, at]) => at)).toEqual([now])
    return seen[0][0]
  })
  expect(new Set(names)).toEqual(new Set(["work", "busy"]))
  expect(names.every((name, nth) => name !== names[nth - 1])).toBe(true)
})

it("answers with the whole quiet loop, its event too", () => {
  const tempo = createTempo({ work: { ms: [100, 100, 100, 100], again: [1, 0] } })
  tempo.want("idle", 0)
  tempo.greet(0)
  expect([0, 100, 200, 300, 400].map((now) => tempo.at(now)?.frame)).toEqual([
    0,
    1,
    2,
    3,
    undefined,
  ])
})

it("ends the loop it is in and does not begin another one for a greeting meanwhile", () => {
  const tempo = createTempo(WORKS)
  tempo.want("idle", 0)
  tempo.greet(0)
  tempo.at(0)
  tempo.greet(400)
  expect(begins(tempo, 400, 3000).filter(([, at]) => at > 500)).toEqual([])
})

it.each(["busy", "wait"])("goes on as before when it is greeted while it acts %s", (situation) => {
  const plays = (greeted) => {
    const tempo = createTempo(WORKS, { random: () => 0 })
    begins(tempo, 0, 1200, situation)
    if (greeted) tempo.greet(1200)
    return [...begins(tempo, 1200, 5000, situation), ...begins(tempo, 6200, 9000)]
  }
  expect(plays(true)).toEqual(plays(false))
})

it("wakes up, stands still for a moment and then moves; one that was stopped does not", () => {
  const sleeper = () => {
    const tempo = createTempo({ ...WORKS, sleep: { ms: [1500, 1500] } })
    begins(tempo, 0, 1600, "sleep")
    tempo.greet(1600)
    return tempo
  }
  const [[name, at]] = begins(sleeper(), 1600, 1500)
  expect(["work", "busy"]).toContain(name)
  expect(at).toBe(2200)
  const stopped = begins(sleeper(), 1600, 8000, "sleep")
  expect(new Set(stopped.map(([shown]) => shown))).toEqual(new Set(["sleep"]))
})

it("lets a greeting go that found no place for long", () => {
  let free = false
  const tempo = createTempo(WORKS, { may: () => free })
  tempo.want("idle", 0)
  tempo.greet(0)
  expect(begins(tempo, 0, 5000)).toEqual([])
  free = true
  expect(begins(tempo, 5000, 3000)).toEqual([])
})

it("moves before the others of a crowd when it is greeted, not before those that ask", () => {
  const plays = (calls) => {
    const stage = createStage(3)
    for (const who of ["a", "b", "c"]) stage.may(who, calls)
    const tempo = createTempo(WORKS, { may: (_, greeted) => stage.may("her", greeted) })
    tempo.want("idle", 0)
    tempo.greet(0)
    return !!tempo.at(0)
  }
  expect([plays(false), plays(true)]).toEqual([true, false])
})

it("notices a pointer that stays, once until it has left her box", () => {
  const visit = createVisit()
  let moves = 0
  const sees = (now, where, moved = true) => {
    if (moved) moves++
    return visit.look(now, moves, where !== "off", () => where === "her")
  }
  // Only passing by, and one that rests where she comes up.
  expect([sees(0, "her"), sees(100, "off"), sees(200, "off")]).toEqual([false, false, false])
  expect([sees(300, "her", false), sees(600, "her", false)]).toEqual([false, false])
  expect([sees(700, "her"), sees(800, "her", false), sees(850, "her", false)]).toEqual([
    false,
    false,
    true,
  ])
  // Beside her, within her box, and back again.
  expect([sees(1000, "beside"), sees(1100, "her"), sees(1400, "her")]).toEqual([
    false,
    false,
    false,
  ])
  expect([sees(1500, "off"), sees(1600, "her"), sees(1800, "her")]).toEqual([false, false, true])
})
