import { expect, it } from "vitest"

import { aboveBars, around } from "@/features/pointing/where"

const bar = (top, bottom) => ({ top, bottom, height: bottom - top })

it.each([
  ["at the right side", 218, 389],
  ["at the left side", 1, 120],
  ["in the middle", 100, 200],
])("the whole frame of a control %s is in the page", (_, left, right) => {
  const rect = { left, right, top: 300, bottom: 344, width: right - left, height: 44 }
  const { frame } = around(rect, null, { width: 390, height: 844 })
  const from = parseFloat(frame.left)
  const to = from + parseFloat(frame.width)
  expect(from).toBeGreaterThanOrEqual(0)
  expect(from).toBeLessThanOrEqual(left)
  expect(to).toBeLessThanOrEqual(390)
  expect(to).toBeGreaterThanOrEqual(right)
})

it.each([
  ["the navigation", [bar(799, 844)], 799],
  ["a composer with the strip of creatures above it", [bar(734, 836), bar(682, 728)], 682],
  ["a composer, with the strip at the top of a tablet", [bar(0, 44), bar(734, 836)], 734],
  ["no bar that is hidden", [bar(799, 844), bar(700, 700)], 799],
])("a waiting line stands above %s", (_, bars, top) => {
  const bottom = parseFloat(aboveBars(bars, 844))
  expect(844 - bottom).toBeLessThan(top)
  expect(844 - bottom).toBeGreaterThan(top - 40)
})
