// @vitest-environment node
import { describe, expect, it } from "vitest"

import { stage } from "@/features/graph/testing/dragging"
import { jumpOf } from "@/features/graph/testing/steadiness"
import { TEAMS } from "@/features/graph/testing/teams"
import { glideOf } from "./glide"

const right = (points) =>
  points.slice(1).every((p, i) => {
    const q = points[i]
    return Math.abs(p.x - q.x) < 0.5 || Math.abs(p.y - q.y) < 0.5
  })
const at = (points) => [points[0], points.at(-1)]

/** Every change of course while the busiest creature of a team is dragged down and to the right. */
async function changesOf(team, view, aspect) {
  const s = await stage(TEAMS[team], view, aspect)
  const id = [...s.boxes().keys()][0]
  const start = s.boxes().get(id)
  const out = []
  let last = s.lines()
  for (let k = 1; k <= 60; k++) {
    s.dragTo(id, { x: start.x + 8 * k, y: start.y + 8 * k })
    const now = s.lines()
    for (const [line, { points }] of now) {
      const before = last.get(line).points
      if (jumpOf(before, points) > 24) out.push([before, points])
    }
    last = now
  }
  return out
}

describe.each([
  ["down", 1],
  ["right", 2.1],
])("a line that takes another course in a drawing that runs %s", (direction, aspect) => {
  it("goes there from where it is, right-angled and from port to port", async () => {
    const changes = await changesOf("twelve", "network", aspect)
    expect(changes.length).toBeGreaterThan(3)
    for (const [before, now] of changes) {
      const glide = glideOf(before, now, direction)
      // The port at the dragged card has gone on by one step already.
      expect(jumpOf(before, glide.at(0))).toBeLessThanOrEqual(8)
      expect(glide.at(1)).toEqual(now)
      let last = glide.at(0)
      for (let t = 0.1; t < 1; t += 0.1) {
        const points = glide.at(t)
        expect(right(points)).toBe(true)
        expect(at(points)).toEqual(at(now))
        expect(jumpOf(last, points)).toBeLessThanOrEqual(0.1 * glide.far + 1)
        last = points
      }
    }
  })
})
