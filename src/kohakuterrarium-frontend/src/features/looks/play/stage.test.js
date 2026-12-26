// @vitest-environment node
import { expect, it } from "vitest"

import { createStage } from "@/features/looks/play/stage"
import { createTempo } from "@/features/looks/play/tempo"

it("lets one that calls move at once and takes a place back for it", () => {
  const stage = createStage(3)
  const loop = (...who) => who.map((name) => stage.may(name))
  expect(loop("a", "b", "c", "d")).toEqual([true, true, true, false])
  expect(stage.may("asks", true)).toBe(true)
  expect(loop("a", "b", "c", "d")).toEqual([false, true, true, false])
  stage.leave("asks")
  expect(loop("b", "c", "d", "a")).toEqual([true, true, true, false])
})

it("breaks off its work for a question, not for a short pause", () => {
  const tempo = createTempo({ work: { ms: [900] }, wait: { ms: [900] } })
  tempo.want("busy", 0)
  expect(tempo.at(0).action).toBe("work")
  tempo.want("idle", 100)
  expect(tempo.at(110).action).toBe("work")
  tempo.want("wait", 200)
  expect(tempo.at(200).action).toBe("wait")
})
