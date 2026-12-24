import { expect, it } from "vitest"

import { monthsSince, rangeOf } from "./narrow"

it("offers every month since the oldest session, and asks for all of the last one of a year", () => {
  const now = new Date(2027, 1, 3)
  const months = monthsSince(new Date(2026, 10, 30, 12).toISOString(), now)
  expect(months.map((one) => one.value)).toEqual(["2027-02", "2027-01", "2026-12", "2026-11"])
  expect(monthsSince("", now)).toEqual([])
  expect(rangeOf("2026-12")).toEqual({
    after: new Date(2026, 11, 1).toISOString(),
    before: new Date(2027, 0, 1).toISOString(),
  })
})
