/** Times of a Gem as people say them. Server times are seconds since 1970. */

import { dateText } from "@/platform/time/dateText"

const DAY_MS = 86400000

const dayStart = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate())
/** Whole days from the day of `now` to that of `date`; also right when the clocks change. */
export const daysAway = (date, now) =>
  Math.round((dayStart(date).getTime() - dayStart(now).getTime()) / DAY_MS)

/** `9:05` */
export function clockTime(seconds) {
  const date = new Date(seconds * 1000)
  return `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`
}

/** The day alone: today, yesterday, tomorrow, a weekday near by, else the date. */
export function dayName(seconds, t, locale, now = new Date()) {
  const date = new Date(seconds * 1000)
  const away = daysAway(date, now)
  const near = { 0: "gems.day.today", 1: "gems.day.tomorrow", [-1]: "gems.day.yesterday" }[away]
  if (near) return t(near)
  if (Math.abs(away) < 7) return dateText(date, { weekday: "long" }, locale)
  return dateText(date, { month: "long", day: "numeric" }, locale)
}

/** A time that comes: the clock alone today, with the day before it on another one. */
export function whenNext(seconds, t, locale, now = new Date()) {
  if (daysAway(new Date(seconds * 1000), now) === 0) return clockTime(seconds)
  return t("gems.day.at", { day: dayName(seconds, t, locale, now), time: clockTime(seconds) })
}

/** The rule an entry of the list wakes by, or "". */
export function ruleText(rule, t, locale, now = new Date()) {
  if (!rule) return ""
  if (rule.kind === "once") return whenNext(rule.at, t, locale, now)
  if (rule.kind !== "weekly") return t(`gems.rule.${rule.kind}`, { time: rule.at })
  // 2024-01-01 was a Monday, the server's day 0.
  const day = dateText(new Date(2024, 0, 1 + (rule.day || 0)), { weekday: "long" }, locale)
  return t("gems.rule.weekly", { day, time: rule.at })
}
