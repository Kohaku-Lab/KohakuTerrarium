// @vitest-environment node
import { expect, it } from "vitest"

import { spanText } from "@/platform/time/spanText"

it.each([
  [0, 1, "0 seconds"],
  [59, 1, "59 seconds"],
  [3600, 2, "1 hour"],
  [90061, 1, "1 day"],
  [90061, 2, "1 day 1 hour"],
  [86400 + 120, 2, "1 day"],
])("says %d seconds in %d parts", (seconds, parts, said) => {
  expect(spanText(seconds, "en", parts)).toBe(said)
})
