/** The keys of a `type: schedule` trigger; it has one of them. */
export const SCHEDULE = ["daily_at", "hourly_at", "every_minutes"]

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
