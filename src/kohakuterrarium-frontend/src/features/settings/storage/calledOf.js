import { CLOCK, dateText } from "@/platform/time/dateText"

const WHEN = { year: "numeric", month: "short", day: "numeric", ...CLOCK }

/** What a row is called: the name of its session or what was said first in it, else its creature and when it was last used. */
export function calledOf(item, time, locale) {
  const date = new Date(time || NaN)
  const when = Number.isNaN(date.getTime()) ? "" : dateText(date, WHEN, locale)
  return item.title || [item.creature, when].filter(Boolean).join(" · ") || item.name
}
