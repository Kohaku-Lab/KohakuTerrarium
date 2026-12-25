/** Times of a Gem as people say them. Server times are seconds since 1970. */

import { clockTime } from "@/platform/time/clockTime"
import { dateText } from "@/platform/time/dateText"
import { WEEKDAYS, daysText } from "@/platform/time/dayNames"
import "@/platform/i18n/gemsTexts"

const DAY_MS = 86400000

const dayStart = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate())
/** Whole days from the day of `now` to that of `date`; also right when the clocks change. */
export const daysAway = (date, now) =>
  Math.round((dayStart(date).getTime() - dayStart(now).getTime()) / DAY_MS)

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
  if (!["weekly", "monthly"].includes(rule.kind))
    return t(`gems.rule.${rule.kind}`, { time: rule.at })
  const days = rule.days || [WEEKDAYS[rule.day || 0]]
  return `${daysText(days, t, locale)} ${rule.at}`
}
