/** When a timer, a schedule or a happening fires, told in words. */

import { HAPPENINGS, NAMED, happeningOf } from "@/features/triggers/happenings"
import { daysOf, timeOf } from "@/features/triggers/schedule"
import "@/platform/i18n/studioTexts"
import { daysText } from "@/platform/time/dayNames"

/** `seconds` as "every 5 minutes" in `t`'s language: the largest unit that fits evenly. */
export function everyText(seconds, t) {
  const s = Number(seconds)
  if (!(s > 0)) return ""
  const [unit, size] = [
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
    ["second", 1],
  ].find(([, one]) => s >= one && s % one === 0) || ["second", 1]
  const n = s / size
  return n === 1 ? t(`raise.every.${unit}`) : t(`raise.every.${unit}s`, { n })
}

/** What has to happen, in words. */
function happeningText({ what, which = "", between }, t) {
  const named = which && NAMED[what] ? `${what}Named` : what
  const said = HAPPENINGS.includes(what)
    ? t(`raise.on.${named}`, { name: which })
    : t("raise.on.other", { what })
  if (!between) return said
  return t("raise.on.between", { when: said, start: between[0], end: between[1] })
}

/** When a trigger fires that has a clock or waits for a happening, in words. */
export function timeText(trigger, t) {
  if (trigger.interval != null || trigger.type === "timer")
    return everyText(trigger.interval ?? 60, t)
  const days = daysText(daysOf(trigger), t)
  const rule = happeningOf(trigger)
  if (rule) {
    const happens = happeningText(rule, t)
    return days ? t("raise.on.days", { days, when: happens }) : happens
  }
  const { key, value } = timeOf(trigger)
  if (key === "daily_at")
    return days ? t("raise.at.daysAt", { days, time: value }) : t("raise.at.daily", { time: value })
  const every =
    key === "every_minutes" ? everyText(value * 60, t) : t("raise.at.hourly", { n: value })
  return days ? t("raise.at.daysEvery", { days, every }) : every
}
