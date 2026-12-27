import { describe, expect, it } from "vitest"

import { finiteNumber, formatDateTime, windowLabel } from "./usageFormat"

describe("usageFormat", () => {
  it("shortens a date to the minute, and says nothing of a time that is not known", () => {
    const epoch = Date.parse("2026-09-23T00:59:14Z") / 1000
    const options = { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }
    expect(formatDateTime(epoch, "compact")).toBe(
      new Date(epoch * 1000).toLocaleString(undefined, options),
    )
    for (const none of [null, Infinity]) expect(formatDateTime(none, "compact")).toBe("")
  })

  it("keeps numeric zero and rejects missing or non-finite values", () => {
    expect(finiteNumber(0)).toBe(0)
    for (const value of ["0", " ", [], {}, null, undefined, "nope", Number.NaN, Infinity, true])
      expect(finiteNumber(value)).toBeNull()
  })

  it.each([
    [300, ".hours 5"],
    [299, ".hours 5"],
    [1440, ".days 1"],
    [10080, ".days 7"],
    [2160, ".hours 36"],
    [20, ".minutes 20"],
    [null, ""],
    [0, ""],
  ])("names a window of %s minutes by its length", (minutes, ending) => {
    const t = (key, { count } = {}) => (count ? `${key} ${count}` : key)
    expect(windowLabel(minutes, t)).toBe(`providers.window${ending}`)
  })
})
