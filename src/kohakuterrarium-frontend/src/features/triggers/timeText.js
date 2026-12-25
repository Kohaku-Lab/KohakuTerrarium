/** When a timer or a schedule fires, told in words. */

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

/** When a timer or a schedule fires, in words. */
export function timeText(trigger, t) {
  if (trigger.interval != null || trigger.type === "timer")
    return everyText(trigger.interval ?? 60, t)
  const { key, value } = timeOf(trigger)
  const days = daysText(daysOf(trigger), t)
  if (key === "daily_at")
    return days ? t("raise.at.daysAt", { days, time: value }) : t("raise.at.daily", { time: value })
  const every =
    key === "every_minutes" ? everyText(value * 60, t) : t("raise.at.hourly", { n: value })
  return days ? t("raise.at.daysEvery", { days, every }) : every
}
