import { happeningOf } from "@/features/triggers/happenings"
import { MONTH_DAYS, WEEKDAYS, readDays } from "@/platform/time/dayNames"

/** The keys of a `type: schedule` trigger that say its time; it has one of them. */
export const SCHEDULE = ["daily_at", "hourly_at", "every_minutes"]

/** What a time of each kind begins with, and the numbers it can be. */
export const FIRST = { daily_at: "09:00", hourly_at: 0, every_minutes: 30 }
export const RANGE = { hourly_at: [0, 59], every_minutes: [1, 1440] }

const two = (n) => String(n).padStart(2, "0")

/** The one time of a schedule: `{ key, value }`, that of a day as `hh:mm`. */
export function timeOf(trigger) {
  const given = { ...trigger, ...(trigger.options || {}) }
  const key = SCHEDULE.find((one) => given[one] != null) || "daily_at"
  const value = given[key] ?? ""
  // YAML reads 10:30 without quotes as the minutes since midnight.
  const clock = key === "daily_at" && typeof value === "number"
  return { key, value: clock ? `${two(Math.floor(value / 60))}:${two(value % 60)}` : value }
}

/** The days on which a schedule counts, in order; none for every day. */
export const daysOf = (trigger) => readDays(trigger.options?.days ?? trigger.days)

/** All that says when a trigger wakes a creature: its time or what happens, and its days. */
export function whenOf(trigger) {
  const { key, value } = timeOf(trigger)
  const days = daysOf(trigger)
  return { ...(happeningOf(trigger) || { [key]: value }), ...(days.length ? { days } : {}) }
}

/** The kinds of days one picks from, each with the day it begins with. */
export const KINDS = {
  week: { days: WEEKDAYS, first: "mon" },
  month: { days: MONTH_DAYS, first: 1 },
}

/** Whether `days` are weekdays ("week"), days of the month ("month"), "both", or every day (""). */
export function kindOf(days) {
  const has = Object.keys(KINDS).filter((kind) =>
    days.some((day) => KINDS[kind].days.includes(day)),
  )
  return has.length > 1 ? "both" : has[0] || ""
}
