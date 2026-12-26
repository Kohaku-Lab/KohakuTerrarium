// @vitest-environment node
import { expect, it } from "vitest"

import { columnsOf, waysOf } from "@/features/studio/design/team/stage/places"
import { route } from "@/features/studio/design/team/stage/routes"

const box = (x, y, w = 100, h = 80) => ({
  l: x - w / 2,
  r: x + w / 2,
  t: y - h / 2,
  b: y + h / 2,
  x,
  y,
})

/** Whether the line of a route touches a box, looked at every pixel of its corners. */
function meets(path, { l, r, t, b }) {
  const points = [...path.matchAll(/(-?[\d.]+) (-?[\d.]+)/g)].map((one) => [+one[1], +one[2]])
  return points.some(([x, y], at) => {
    if (!at) return false
    const [u, v] = points[at - 1]
    const steps = Math.ceil(Math.hypot(x - u, y - v)) || 1
    return Array.from({ length: steps + 1 }, (_, i) => i / steps).some((k) => {
      const [px, py] = [u + (x - u) * k, v + (y - v) * k]
      return px > l && px < r && py > t && py < b
    })
  })
}

it("puts whoever is handed something after the one it comes from, and a circle ends", () => {
  const hand = (from, to) => ({ from, to })
  expect(columnsOf(["a", "b", "c"], { wires: [hand("a", "b"), hand("b", "c")] })).toEqual([
    ["a"],
    ["b"],
    ["c"],
  ])
  expect(columnsOf(["a", "b"], { wires: [hand("a", "b"), hand("b", "a")] })).toEqual([["a"], ["b"]])
  const talk = { name: "desk", listens: ["b"], sends: ["b"] }
  expect(
    columnsOf(["a", "b"], { channels: [talk] })
      .flat()
      .sort(),
  ).toEqual(["a", "b"])
})

it("leads the user to every channel, and to the first one where there is none", () => {
  const ids = (facts) => waysOf(["a", "b"], facts).map((one) => one.id)
  expect(ids({ channels: [{ name: "desk", listens: ["a"], sends: ["b"] }] })).toEqual([
    "you>#desk",
    "#desk>a",
    "b>#desk",
  ])
  expect(ids({ wires: [{ from: "a", to: "b" }] })).toEqual(["you>a", "a>b"])
})

// Three under each other in one column, as on a screen, and in two columns, as on a phone.
const [first, second, third] = [box(200, 100), box(200, 300), box(200, 500)]
const [channel, left, below, right] = [
  box(195, 30, 80, 40),
  box(100, 160),
  box(100, 360),
  box(290, 160),
]
it.each([
  ["from the last one up to the first", { a: third, b: first }, [second]],
  ["from the first one down to the last", { a: first, b: third }, [second]],
  [
    "down past those above, on a phone",
    { a: channel, b: below, stacked: true, middle: 195 },
    [left, right],
  ],
  [
    "back up to the channel, on a phone",
    { a: below, b: channel, stacked: true, middle: 195, back: true },
    [left, right],
  ],
])("draws a line %s beside who stands between", (_, way, between) => {
  const { path } = route({ id: "x", ...way })
  expect(between.filter((one) => meets(path, one))).toEqual([])
})
