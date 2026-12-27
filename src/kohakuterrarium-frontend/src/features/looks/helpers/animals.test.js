// @vitest-environment node
import { expect, it } from "vitest"

import { ANIMALS, rowHeight, rowWidth, swims } from "@/features/looks/helpers/animals"

it.each([
  ["all the room there is", { subagents: 2, commands: 1 }, 58, 900, 58],
  ["two sub-agents beside a large figure in a narrow chat", { subagents: 2, commands: 0 }, 86, 214],
  ["more than are drawn", { subagents: 5, commands: 7 }, 58, 246],
  ["the dock lies on nearly all of the edge", { subagents: 1, commands: 0 }, 58, 12, 0],
])("a row of helpers is not cut by the edge of the chat: %s", (_, counts, height, room, is) => {
  const now = rowHeight(counts, height, room)
  if (is === undefined) expect(now).toBeGreaterThanOrEqual(16)
  else expect(now).toBe(is)
  if (now) expect(rowWidth(counts, now)).toBeLessThanOrEqual(room)
})

it.each(["fish", "axolotl"])(
  "each %s swims all of its loop, all of them change together, two not in step",
  (kind) => {
    const { ms } = ANIMALS[kind]
    const crowd = [0.05, 0.4, 0.93]
    const seen = crowd.map(() => new Set())
    for (let now = 12_345; now < 15_345; now += swims(ms, now, 0).lasts) {
      const all = crowd.map((part) => swims(ms, now, part))
      all.forEach(({ cell }, n) => seen[n].add(cell))
      expect(new Set(all.map(({ lasts }) => lasts)).size).toBe(1)
      expect(new Set(all.map(({ cell }) => cell)).size).toBe(crowd.length)
    }
    for (const cells of seen) expect(cells.size).toBe(ms.length)
  },
)
