// @vitest-environment node
import { expect, it } from "vitest"

import { nearestTo } from "./nearest"

const box = (id, x, y) => ({ id, x, y, width: 100, height: 40 })
const here = box("here", 0, 0)
const others = [box("right", 300, 20), box("aside", 200, 400), box("below", 10, 200)]

it.each([
  ["the one straight on before a nearer one far aside", [1, 0], "right"],
  ["the next one down", [0, 1], "below"],
  ["none where nothing lies that way", [0, -1], undefined],
])("finds %s", (_, way, id) => {
  expect(nearestTo(here, [here, ...others], way)?.id).toBe(id)
})
