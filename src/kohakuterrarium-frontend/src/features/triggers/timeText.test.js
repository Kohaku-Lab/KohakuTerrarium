import { expect, it } from "vitest"

import { everyText } from "./timeText"

const t = (key, values) => (values ? `${values.n} ${key}` : key)

it.each([
  [1, "raise.every.second"],
  [90, "90 raise.every.seconds"],
  [60, "raise.every.minute"],
  [5400, "90 raise.every.minutes"],
  [7200, "2 raise.every.hours"],
  [86400, "raise.every.day"],
  [0, ""],
  ["soon", ""],
])("tells %s seconds in the largest unit that fits", (seconds, words) => {
  expect(everyText(seconds, t)).toBe(words)
})
