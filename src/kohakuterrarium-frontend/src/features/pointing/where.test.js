import { expect, it } from "vitest"

import { aboveBars } from "@/features/pointing/where"

const bar = (top, bottom) => ({ top, bottom, height: bottom - top })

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
