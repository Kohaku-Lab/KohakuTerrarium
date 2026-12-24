import { afterEach, describe, expect, it, vi } from "vitest"

import { finiteNumber, formatDateTime, remainingPercent } from "./usageFormat"

afterEach(() => vi.useRealTimers())

describe("usageFormat", () => {
  it("uses minute precision for compact dates and keeps dates on older updates", () => {
    const epoch = Date.parse("2026-09-23T00:59:14Z") / 1000
    vi.useFakeTimers({ toFake: ["Date"] })
    vi.setSystemTime(new Date(epoch * 1000))
    const options = { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }
    expect(formatDateTime(epoch, "compact")).toBe(
      new Date(epoch * 1000).toLocaleString(undefined, options),
    )
    expect(formatDateTime(epoch, "updated")).toBe(
      new Date(epoch * 1000).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }),
    )
    vi.setSystemTime(new Date((epoch + 86400) * 1000))
    expect(formatDateTime(epoch, "updated")).toBe(
      new Date(epoch * 1000).toLocaleString(undefined, options),
    )
    expect(formatDateTime(null, "compact")).toBe("")
    expect(formatDateTime(Infinity, "updated")).toBe("")
  })

  it("keeps numeric zero and rejects missing or non-finite values", () => {
    expect(finiteNumber(0)).toBe(0)
    for (const value of ["0", " ", [], [0], {}]) expect(finiteNumber(value)).toBeNull()
    expect(finiteNumber(null)).toBeNull()
    expect(finiteNumber(undefined)).toBeNull()
    expect(finiteNumber("")).toBeNull()
    expect(finiteNumber("nope")).toBeNull()
    expect(finiteNumber(Number.NaN)).toBeNull()
    expect(finiteNumber(Number.POSITIVE_INFINITY)).toBeNull()
    expect(finiteNumber(true)).toBeNull()
    expect(finiteNumber(false)).toBeNull()
  })

  it("derives remaining only from a finite used percent", () => {
    expect(remainingPercent(1)).toBe(99)
    expect(remainingPercent(0)).toBe(100)
    expect(remainingPercent(100)).toBe(0)
    expect(remainingPercent(null)).toBeNull()
    expect(remainingPercent(Number.NaN)).toBeNull()
    expect(remainingPercent(false)).toBeNull()
  })
})
