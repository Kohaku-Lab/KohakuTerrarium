import { expect, it } from "vitest"

import { everyText, timeText } from "./timeText"

const t = (key, values) =>
  [values?.time ?? values?.n, key].filter((one) => one !== undefined).join(" ")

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

it.each([
  [{ type: "timer" }, "raise.every.minute"],
  [{ daily_at: "09:00" }, "09:00 raise.at.daily"],
  // What YAML makes of 9:05 without quotes.
  [{ options: { daily_at: 545 } }, "09:05 raise.at.daily"],
  [{ hourly_at: 0 }, "0 raise.at.hourly"],
  [{ every_minutes: 120 }, "2 raise.every.hours"],
  [{ daily_at: "09:00", days: ["thu", "mon"] }, "09:00 raise.at.daysAt"],
  [{ hourly_at: 5, options: { days: "5, 31" } }, "raise.at.daysEvery"],
  [{ what: "charging" }, "raise.on.charging"],
  [{ options: { what: "tag" } }, "raise.on.tag"],
  [{ what: "tag", which: "desk" }, "raise.on.tagNamed"],
  [{ what: "arrived", which: "home" }, "raise.on.arrivedNamed"],
  [{ what: "left" }, "raise.on.left"],
  [{ what: "charging", which: "desk" }, "raise.on.charging"],
  [{ what: "rain" }, "raise.on.other"],
  [{ what: "tag", between: ["18:00", "06:00"] }, "raise.on.between"],
  [{ what: "tag", days: ["mon"] }, "raise.on.days"],
])("tells when %o wakes it", (trigger, words) => {
  expect(timeText({ type: "schedule", ...trigger }, t)).toBe(words)
})
