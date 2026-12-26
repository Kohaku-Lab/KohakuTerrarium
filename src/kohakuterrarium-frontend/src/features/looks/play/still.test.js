// @vitest-environment node
import { expect, it } from "vitest"

import described from "@/features/looks/pictures/animals/animals.json"
import { createStills, stillIn } from "@/features/looks/play/still"
import { ownLooks } from "@/features/looks/store/ownLooks"
import stills from "../../../../../kohakuterrarium/looks/stills.json"

const loop = { ms: Array(16).fill(100) }
const act = { ms: [1000] }

/** What is shown after each step ([second, situation, more]) of `script`. */
function shows(look, script) {
  const figure = createStills(look)
  return script.map(([second, situation, more]) => {
    const at = figure.at(second * 1000, situation, more)
    return at && `${at.name}/${at.frame + 1}`
  })
}

it("shows what happens, and stays with its picture until something else does", () => {
  const look = {
    loops: { work: loop, busy: loop, sleep: loop, tea: act, rain: act },
    acts: { tea: { mood: "glad" }, rain: { mood: "sorry" } },
    stills: { work: "work/6", busy: "busy/5", wait: "busy/13", sleep: "sleep/4" },
  }
  const script = [
    [0, "idle", undefined, null],
    [1, "busy", undefined, "work/6"],
    [15, "busy", undefined, "work/6"],
    // Work that waits for the user in between is one piece of long work.
    [16, "wait", undefined, "busy/13"],
    [17, "busy", undefined, "busy/5"],
    [22, "idle", undefined, "tea/1"],
    [100, "idle", undefined, "tea/1"],
    [200, "sleep", undefined, "sleep/4"],
    // Short work, long work that the user stopped, and work that failed.
    [300, "busy", undefined, "work/6"],
    [302, "idle", undefined, null],
    [303, "busy", undefined, "busy/5"],
    [340, "idle", { finished: false }, null],
    [341, "busy", undefined, "work/6"],
    [342, "fail", undefined, "rain/1"],
    [343, "idle", { holds: "tea" }, "tea/1"],
  ]
  expect(shows(look, script)).toEqual(script.map(([, , , picture]) => picture))
})

it("shows the first frame of a loop its user has drawn, and the leaning picture for what is missing", () => {
  const script = [
    [0, "busy"],
    [1, "wait"],
    [2, "sleep"],
  ]
  expect(shows({ loops: { work: loop, sleep: act } }, script)).toEqual(["work/1", null, "sleep/1"])
})

it("has a frame of KT's own looks for all they do, and one while they wait", () => {
  const wrong = []
  const check = (id, loops, names) => {
    for (const name of names) {
      const at = stills[id]?.[name] && stillIn(loops, stills[id], name)
      if (!at || !(at.frame in loops[at.name].ms)) wrong.push(`${id} ${name}`)
    }
  }
  for (const [id, { loops }] of ownLooks) {
    const drawn = Object.keys(loops).filter((name) => loops[name].ms.length > 1)
    check(id, loops, new Set([...drawn, "wait"]))
  }
  for (const [kind, swims] of Object.entries(described)) check(kind, { swim: swims }, ["swim"])
  expect(wrong).toEqual([])
})
